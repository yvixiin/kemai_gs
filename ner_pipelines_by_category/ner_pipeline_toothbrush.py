#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
牙刷NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test_toothbrush.csv"
OUTPUT_FILE = "ner_results_toothbrush.csv"
CACHE_FILE = "ner_cache_toothbrush.json"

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

# --- 优化后的提示词 (牙刷专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【牙刷】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“宽头”、“软毛”等词汇已经是 **[品类]**（如“软毛牙刷”）的一部分，则 **严禁** 再将其单独提取为 **[功能特性]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：高露洁、佳洁士、黑人、好来、舒客、狮王、惠百施、青蛙、三笑、倍加洁、纳美、冷酸灵、云南白药、小米、素士、飞利浦、欧乐B、Usmile、拜尔、罗曼。
   - **[子品牌/系列]**：产品系列名。
     - 常见：细丝、炭丝、宽头、万毛、正畸、声波、电动、儿童、情侣、巧虎、小猪佩奇。
   - **[品类]**：核心产品形态。
     - 常见：牙刷、电动牙刷、牙刷头、儿童牙刷、软毛牙刷、硬毛牙刷、正畸牙刷、牙缝刷、电动牙刷头。
   - **[口味1]** / **[口味2]** / **[口味3]**：
     - **严禁填入**。牙刷属于非食品类，没有“口味”属性。所有类似“薄荷”、“草莓”等香型描述，**必须**填入 **[特性]** 字段。
   - **[加工工艺]**：
     - 常见：磨尖、植毛、注塑、软胶、抗菌、竹炭、备长炭、声波震动、磁悬浮。
   - **[认证/标准]**：认证/标准，如有机认证、ISO 9001、3C。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - **指第一个被识别到的功能属性**。
     - 常见：软毛、硬毛、中毛、超软、细毛、宽头、洁齿、护龈、美白、去渍、按摩、正畸、便携、旅行、月子、孕妇、儿童、薄荷香、草莓香。
   - **[功能1]** / **[功能2]** / **[功能3]**：(如有多个功能，依次填入)
     - 常见：去屑、柔顺、控油等。
   - **[设计类型]**：设计类型，如换头装、折叠式、伸缩式、分体式、磁吸式、卡扣式、插拔式。
   - **[套装/组合]**：套装/组合，如礼盒、套装、组合装。
   - **[包装类型]**：如盒装、卡装、袋装、筒装。
   - **[包装材质]**：如“玻璃瓶”、“铝罐”、“可降解纸盒”。
   - **[包装数量]**：如*2、x3、2支、3支、10支、1套、整箱。
   - **[包装单位]**：如支、把、套、盒、卡。
   - **[规格]**：通常指刷头尺寸或长度，但牙刷较少标净含量，可填具体型号或尺寸描述。
   - **[容量]**：如1TB, 300mAh，常见于容器、电池、存储设备。
   - **[尺寸]**：如小头、大头、标准、0.01mm（刷毛直径）。
   - **[颜色]**：如粉色、蓝色、白色、黑色、混色。
   - **[材质]**：如PBT、尼龙、PP、TPE、硅胶。
   - **[产地]**：产地。
   - **[等级]**：如一级。
   - **[纯度]**：如100%、53度、53%vol、纯、纯正。
   - **[适用人群/对象]**：如婴幼儿、孕妇、男性专用、老人。
   - **[场景]**：如家庭、旅行、酒店、正畸、月子。
   - **[型号]**：如T100、D12、HX6730等具体型号。

参考示例（Few-Shot）：
1. 「狮王细齿洁弹力护龈牙刷4支装软毛」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "狮王", "子品牌/系列": "细齿洁", "品类": "牙刷", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "弹力护龈", "特性2": "软毛", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", 
       "包装类型": "卡装", "包装材质": "", "包装数量": "4支", "包装单位": "支", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「飞利浦电动牙刷HX6730成人声波震动」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "飞利浦", "子品牌/系列": "", "品类": "电动牙刷", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "声波震动", "认证/标准": "", 
       "特性1": "成人", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", 
       "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": "HX6730"
   }}

3. 「惠百施宽头牙刷65孔超软毛2支」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "惠百施", "子品牌/系列": "", "品类": "牙刷", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "宽头", "特性2": "超软毛", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", 
       "包装类型": "", "包装材质": "", "包装数量": "2支", "包装单位": "支", 
       "规格": "", "容量": "", "尺寸": "65孔", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

4. 「青蛙儿童牙刷软毛3-6-12岁小头」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "青蛙", "子品牌/系列": "", "品类": "儿童牙刷", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "软毛", "特性2": "小头", "特性3": "3-6-12岁", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", 
       "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "小头", "颜色": "", "材质": "", "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "儿童", "型号": ""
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
