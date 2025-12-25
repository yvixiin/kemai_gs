#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
API_KEY = os.getenv("SILICONFLOW_API_KEY", "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot")
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数
INPUT_FILE = "../category_csv/食用油.csv"
OUTPUT_FILE = "ner_results_edible_oil.csv"
CACHE_FILE = "ner_cache_edible_oil.json"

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

# --- 优化后的提示词 (食用油专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【食用油】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“花生”、“玉米”等词汇已经是 **[品类]**（如“花生油”、“玉米油”）的一部分，则 **严禁** 再将其单独提取为 **[材质]** 或 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：金龙鱼、鲁花、福临门、多力、西王、长寿花、道道全、胡姬花、刀唛、鹰唛、狮球唛、海天、邦淇、红蜻蜓、菜子王、绿宝、盛洲、长康、金浩、九三、香满园、欧丽薇兰。
   - **[子品牌/系列]**：产品系列名。
     - 常见：油司令、黄金3益、5S、零反式脂肪、天赐良谷、外婆乡、谷维多、纯正、本香、浓香风味。
   - **[品类]**：核心产品形态。
     - 常见：花生油、大豆油、玉米油、菜籽油、葵花籽油、橄榄油、调和油、山茶油、亚麻籽油、稻米油、芝麻油、胚芽油、色拉油、植物油。
   - **[口味]**：具体风味描述。
     - **强制规则**：凡是包含"风味"二字的词（如"四川风味"、"汉中风味"、"巴蜀风味"），**必须**归入[口味]列。
     - 其他：浓香、清香、特香、原香、纯香、醇香。
   - **[附加口味]**：次要的口味描述。
   - **[加工工艺]**：
     - 常见：压榨、浸出、古法、物理压榨、小榨、土榨、冷榨、熟榨、精炼。
   - **[功能特性]**：**第一优先级的功能属性**（优先提取）。
     - 常见：非转基因、有机、100%、纯正、鲜胚、低芥酸、零添加、初榨、特级初榨。
   - **[附加功能特性]**：**第二优先级的功能属性**。
   - **[包装类型]**：如罐装、听装、袋装、盒装、礼盒装。
   - **[包装数量]**：如*2、x4、。
   - **[包装单位]**：如桶、瓶、袋、罐。
   - **[规格]**：净含量（5L、4L、1.8L、500ml、900ml、20L、10L、5kg、4.5L）。**必须填入**。
   - **[容量]**：食用油/食品的[容量]字段**必须为空**。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：如花生、大豆、玉米（若已在品类中体现，则不重复提取）。
   - **[等级]**：如一级、二级、三级、特级。
   - **[场景]**：如家庭装、餐饮装、福利、送礼。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「海天油司令特香花生油4.9L」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "海天", "子品牌/系列": "油司令", "品类": "花生油", "口味": "特香", "附加口味": "",
       "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "",
       "规格": "4.9L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「红蜻蜓一级物理压榨菜籽油5L」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "红蜻蜓", "子品牌/系列": "", "品类": "菜籽油", "口味": "", "附加口味": "",
       "加工工艺": "物理压榨", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "",
       "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "一级", "场景": "", "型号": ""
   }}

3. 「西瑞汉中风味压榨原香菜籽油5L」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "西瑞", "子品牌/系列": "", "品类": "菜籽油", "口味": "汉中风味", "附加口味": "原香",
       "加工工艺": "压榨", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "",
       "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

4. 「邦淇100%浓香菜籽油5L」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "邦淇", "子品牌/系列": "", "品类": "菜籽油", "口味": "浓香", "附加口味": "",
       "加工工艺": "", "功能特性": "100%", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "",
       "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "",
    "口味1": "", "口味2": "", "口味3": "",
    "加工工艺": "", "认证/标准": "",
    "特性1": "", "特性2": "", "特性3": "",
    "功能1": "", "功能2": "", "功能3": "",
    "设计类型": "", "套装/组合": "",
    "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "",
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
    print("Starting processing...")
    sem = asyncio.Semaphore(CONCURRENCY)
    async with aiohttp.ClientSession() as session:
        print("Session created.")
        tasks = [process_item(session, item, cache, monitor, sem) for item in items]
        print(f"Created {len(tasks)} tasks.")
        results = await asyncio.gather(*tasks)
    print("Processing finished.")
    
    # 保存缓存
    save_cache(cache)
    
    # 写入结果
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for res in results:
            # 展平结果
            row = {
                "barcode": res.get('barcode', ''),
                "product_name": res.get('product_name', '') or res.get('name', ''),
            }
            # 填充提取字段
            for k, v in FIELD_MAP.items():
                row[v] = res.get(v, '')
            writer.writerow(row)
            
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下aiohttp可能需要此策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    asyncio.run(main())
