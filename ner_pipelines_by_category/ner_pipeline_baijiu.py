#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
白酒NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
import random
import re
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数
INPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\category_csv\白酒.csv"
OUTPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_results_白酒.csv"
CACHE_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_cache_白酒.json"

if len(sys.argv) > 3:
    INPUT_FILE = sys.argv[1]
    OUTPUT_FILE = sys.argv[2]
    CACHE_FILE = sys.argv[3]
    print(f"Using command line args:\nInput: {INPUT_FILE}\nOutput: {OUTPUT_FILE}\nCache: {CACHE_FILE}")


# --- 进度可视化 ---
class ProgressMonitor:
    def __init__(self, total):
        self.total = total
        self.processed = 0
        self.start_time = time.time()
        self.lock = asyncio.Lock()
    
    async def update(self, count=1):
        async with self.lock:
            self.processed += count
            elapsed = time.time() - self.start_time
            speed = self.processed / elapsed if elapsed > 0 else 0
            percent = self.processed / self.total * 100 if self.total > 0 else 0
            remaining = (self.total - self.processed) / speed if speed > 0 else 0
            if self.processed % 5 == 0 or self.processed == self.total:
                print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

# --- 优化后的提示词 (白酒专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【白酒】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心原则（必须严格遵守）：
1. **全覆盖原则（宁滥勿缺）**：
   - 名称中**所有**具有语义的实体词汇都**必须**被识别并填入对应的标签中。
   - **严禁**出现“觉得不合适就不填”的情况。
   - **实体词归类阶梯（防丢失）**：
     - **第一优先级**：优先填入 **[品牌]**（若该字段为空）。
     - **第二优先级**：如果[品牌]已被占用，则填入 **[子品牌/系列]**（若该字段为空）。
     - **第三优先级（兜底）**：如果[品牌]和[子品牌/系列]**都已被占用**，则**必须强制**将该词填入 **[功能特性]** 或 **[附加功能特性]**。
     - **绝对确保信息不丢失**。

2. **一词一用（严禁重复）**：
   - 同一个词（或字符片段）只能归属到一个实体标签中，禁止在多个字段中重复出现。
   - **核心冲突规避**：
     - 如果“白酒”、“大曲”等词汇已经是 **[品类]** 的一部分，则 **严禁** 再将其单独提取为 **[功能特性]** 或 **[口味]**。
     - **品牌分离**：如果品牌名称中包含“酒”字（如“三花酒”），且该词同时表示品类，应尝试将“酒”字归为 **[品类]**，品牌只填“三花”。
     - **例外**：如果品牌是强关联词（如“五粮液”、“剑南春”），通常作为一个整体提取为品牌，此时品类字段应寻找标题中其他的“酒”字；若无其他“酒”字，品类可留空或提取隐含的“酒”（仅当确信时，但原则上优先原文提取）。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - **严禁**将“酒”提取为“白酒”，除非原文明确写了“白酒”。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：茅台(Moutai)、五粮液(Wuliangye)、剑南春、泸州老窖、汾酒、郎酒、洋河、古井贡、西凤、董酒、习酒、水井坊、舍得、国台、金沙、酒鬼酒、红星、牛栏山、江小白、几江、双沟、沱牌、三花。
     - **注意**：去除“股份”、“有限公司”、“酒厂”等后缀，除非它们是品牌名的一部分。
   - **[子品牌/系列]**：产品系列名。
     - 常见：飞天、普五、1618、国窖1573、青花、红花、海之蓝、天之蓝、梦之蓝、年份原浆、窖藏1988、红花郎、青花郎、特曲、头曲、二曲、老白干、大曲、小郎酒、金质、银质、15酱、水晶瓶、经典。
     - **特殊处理**：“特级”、“优级”等词是**[等级]**，严禁归为子品牌。
   - **[品类]**：核心产品形态。
     - 常见：白酒、酒、大曲酒、特曲酒、老酒、原浆酒、小酒、光瓶酒、高粱酒。
     - **注意**：“大曲”、“特曲”如果作为产品名称的核心部分且无其他系列名，可归为系列；若明确修饰“酒”，则归为品类（如“大曲酒”）。
   - **[口味1]** / **[口味2]** / **[口味3]**：**指香型**。
     - 常见：酱香型、浓香型、清香型、兼香型、凤香型、米香型、特香型、芝麻香型、老白干香型、馥郁香型。
     - 提取规则：提取完整的香型描述（如“酱香型”），若只有“酱香”也提取。
   - **[加工工艺]**：
     - 常见：固态发酵、纯粮酿造、陈酿、窖藏、洞藏、地缸发酵。
   - **[认证/标准]**：认证/标准，如有机认证、地理标志产品。
   - **[特性1]** / **[特性2]** / **[特性3]**：**指主要的产品特性**。
     - 常见：年份（10年、20年）、陈酿、原浆、纯粮、手工。
   - **[功能1]** / **[功能2]** / **[功能3]**：通常留空。
   - **[设计类型]**：设计类型。
   - **[套装/组合]**：
     - 常见：礼盒装、双瓶装、整箱装。
   - **[包装类型]**：如瓶装、坛装、桶装、盒装、光瓶。
   - **[包装材质]**：如“玻璃瓶”、“陶瓷坛”。
   - **[包装数量]**：如*6、x2、6瓶、2瓶、整箱。
   - **[包装单位]**：如箱、提、盒、瓶。
   - **[规格]**：净含量（500ml、480ml、1L、100ml）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地（如“贵州”、“四川”、“山西”）。
   - **[等级]**：
     - 常见：优级、一级、特级。
   - **[纯度]**：酒精度。
     - 常见：53度、52度、42度、53%vol、52%vol。
     - **注意**：保留单位（如“度”、“%vol”）。
   - **[适用人群/对象]**：通常留空。
   - **[场景]**：如送礼、宴请、自饮。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「53度茅台飞天带杯500ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "茅台", "子品牌/系列": "飞天", "品类": "白酒", 
       "口味1": "酱香型", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "带杯", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "瓶装", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "53度", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「泸州老窖国窖1573浓香型白酒52度500ml*6瓶整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "泸州老窖", "子品牌/系列": "国窖1573", "品类": "白酒", 
       "口味1": "浓香型", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "整箱", "包装类型": "瓶装", "包装材质": "", "包装数量": "6", "包装单位": "瓶", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "泸州", "等级": "", "纯度": "52度", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「汾酒黄盖玻汾53度475ml清香型」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "汾酒", "子品牌/系列": "玻汾", "品类": "白酒", 
       "口味1": "清香型", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "黄盖", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "光瓶", "包装材质": "玻璃", "包装数量": "", "包装单位": "", 
       "规格": "475ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "山西", "等级": "", "纯度": "53度", "适用人群/对象": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", 
    "口味1": "", "口味2": "", "口味3": "", 
    "加工工艺": "", "认证/标准": "", 
    "特性1": "", "特性2": "", "特性3": "", 
    "功能1": "", "功能2": "", "功能3": "", 
    "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
    "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
}}
"""

# 字段映射
FIELD_MAP = {
    "企业": "enterprise",
    "品牌": "brand",
    "子品牌/系列": "sub_brand",
    "品类": "category",
    "口味1": "flavor_1",
    "口味2": "flavor_2",
    "口味3": "flavor_3",
    "加工工艺": "process",
    "认证/标准": "certification",
    "特性1": "attribute_1",
    "特性2": "attribute_2",
    "特性3": "attribute_3",
    "功能1": "function_1",
    "功能2": "function_2",
    "功能3": "function_3",
    "设计类型": "design_type",
    "套装/组合": "bundle_type",
    "包装类型": "pack_type",
    "包装材质": "pack_material",
    "包装数量": "pack_quantity",
    "包装单位": "pack_unit",
    "规格": "spec",
    "容量": "capacity",
    "尺寸": "size",
    "颜色": "color",
    "材质": "material",
    "产地": "origin",
    "等级": "grade",
    "纯度": "purity",
    "适用人群/对象": "target_user",
    "场景": "scene",
    "型号": "model"
}

OUTPUT_HEADER = ["barcode", "product_name"] + list(FIELD_MAP.values())

# --- 缓存管理 ---
def get_cache_key(item: Dict) -> str:
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('product_name', '')).strip() 
    if not n:
        n = str(item.get('name', '')).strip()
    return f"{b}_{n}"

def load_cache() -> Dict[str, Any]:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print("缓存文件损坏，重新开始...")
            return {}
    return {}

def save_cache(cache: Dict[str, Any]):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

# --- 核心处理逻辑 ---
async def process_item_impl(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor):
    key = get_cache_key(item)
    
    # 检查缓存
    if key in cache:
        await monitor.update()
        return {**item, **cache[key]}
    
    product_name = item.get('product_name', '') or item.get('name', '')
    barcode = item.get('barcode', '')
    
    if not product_name:
        await monitor.update()
        return item
        
    prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=barcode)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    retry_count = 0
    max_retries = 3
    
    while retry_count < max_retries:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    content = data['choices'][0]['message']['content']
                    try:
                        result = json.loads(content)
                        # 标准化结果
                        processed_res = {}
                        for k, v in FIELD_MAP.items():
                            val = result.get(k, '')
                            if isinstance(val, list):
                                val = '|'.join(str(x) for x in val)
                            processed_res[v] = str(val).strip()
                        
                        # 后处理清洗
                        # 1. 包装数量仅保留数字
                        if processed_res.get('pack_quantity'):
                            digits = re.findall(r'\d+', processed_res['pack_quantity'])
                            processed_res['pack_quantity'] = digits[-1] if digits else ""
                        
                        # 2. 容量强制留空 (食品规范)
                        processed_res['capacity'] = ""

                        # 更新缓存
                        cache[key] = processed_res
                        await monitor.update()
                        return {**item, **processed_res}
                    except json.JSONDecodeError:
                        print(f"JSON Parse Error for {product_name}: {content}")
                        break
                elif response.status == 429:
                    retry_count += 1
                    wait_time = random.uniform(1, 3) * retry_count
                    print(f"Rate limit hit for {product_name}, retrying in {wait_time:.1f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"API Error {response.status}: {await response.text()}")
                    break
        except Exception as e:
            print(f"Request failed: {e}")
            retry_count += 1
            await asyncio.sleep(1 * retry_count)
            
    await monitor.update()
    return item

async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor, sem: asyncio.Semaphore):
    async with sem:
        return await process_item_impl(session, item, cache, monitor)

async def main():
    # 读取输入
    items = []
    # Try reading with utf-8-sig (for standard csv) or gbk (for potential legacy csv)
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    except UnicodeDecodeError:
         with open(INPUT_FILE, 'r', encoding='gbk') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    
    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    monitor = ProgressMonitor(len(items))
    
    # 并发处理
    sem = asyncio.Semaphore(CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        tasks = [process_item(session, item, cache, monitor, sem) for item in items]
        results = await asyncio.gather(*tasks)
        
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for item in results:
            # 过滤掉原始CSV中多余的字段，只保留OUTPUT_HEADER中的字段
            filtered_item = {k: item.get(k, '') for k in OUTPUT_HEADER}
            writer.writerow(filtered_item)
            
    print(f"处理完成，结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    asyncio.run(main())
