#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
国产啤酒商品名称NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 
1. 针对DeepSeek V3模型特性进行提示词优化
2. 采用单条高并发模式，提升处理速度
3. 针对啤酒品类特性进行优化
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
CONCURRENCY = 15      # 并发请求数 (提高并发以提升速度)
INPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\category_csv\国产啤酒.csv"
OUTPUT_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_results_国产啤酒.csv"
CACHE_FILE = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category\ner_cache_国产啤酒.json"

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

# --- 优化后的提示词 (啤酒专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【啤酒】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“精酿啤酒”、“小麦白啤”等词汇已经是 **[品类]** 的一部分，则 **严禁** 再将其单独提取为 **[加工工艺]** 或 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：青岛啤酒(Tsingtao)、雪花(Snow)、燕京(Yanjing)、哈尔滨(Harbin)、珠江(Pearl River)、金星、乌苏(Wusu)、蓝带(Blue Ribbon)、百威(Budweiser)、嘉士伯(Carlsberg)、喜力(Heineken)、科罗娜(Corona)、福佳(Hoegaarden)、1664、教士(Franziskaner)、范佳乐、泰山原浆(Taishan)。
     - **注意**：若出现“青岛”、“泰山”等地名且后跟“啤酒”或“原浆”，优先视为品牌。
   - **[子品牌/系列]**：产品系列名。
     - 常见：勇闯天涯、奥古特(Augerta)、U8、纯生(若无其他品牌时可填，否则归为功能)、大绿棒子、经典、冰川、白啤(若作为系列名)、黑金、纯特、清爽。
   - **[品类]**：核心产品形态。
     - 常见：啤酒、白啤酒、黑啤酒、黄啤酒、红啤酒、鲜啤、熟啤、生啤、扎啤、原浆啤酒、精酿啤酒、果味啤酒、菠萝啤(碳酸饮料)。
   - **[口味]**：**指具体风味描述**。
     - 常见：麦香、果味、菠萝味、柠檬味、原味、清爽、淡爽、醇厚、杀口。
   - **[附加口味]**：
     - 如果标题中包含多个口味描述，将**第一个**填入[口味]，**其余所有**填入此处（用|分隔）。
   - **[加工工艺]**：
     - 常见：精酿、原浆、纯生(Draft)、干啤、冰纯、拉格(Lager)、艾尔(Ale)、巴氏杀菌、生酵母。
     - **注意**：“纯生”、“原浆”、“精酿”若未作为品类的一部分，优先填入此处。
   - **[认证/标准]**：认证/标准，如有机认证。
   - **[特性1]** / **[特性2]** / **[特性3]**：**指主要的产品特性**。
     - 常见：28天(保质期)、7天、鲜啤、熟啤（若未归为品类）。
   - **[功能1]** / **[功能2]** / **[功能3]**：功能。
   - **[设计类型]**：设计类型。
   - **[套装/组合]**：
     - 常见：礼盒装、组合装。
   - **[包装类型]**：如听装、瓶装、罐装、桶装。
   - **[包装材质]**：如“玻璃瓶”、“铝罐”。
   - **[包装数量]**：如*12、x9、6听、24瓶、12罐。
   - **[包装单位]**：如箱、提、组、打、包。
   - **[规格]**：净含量（500ml、330ml、1L、450ml）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：酒精度、原麦汁浓度。
     - 常见：8度、10°P、11度、3.3%vol、9度、12度。
     - **注意**：保留单位（如“度”、“°P”、“%vol”）。
   - **[适用人群/对象]**：如成年人。
   - **[场景]**：如聚会、送礼、餐饮。
   - **[型号]**：通常留空。

参考示例（Few-Shot）：
1. 「青岛啤酒奥古特12度听装500ml*12」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "青岛啤酒", "子品牌/系列": "奥古特", "品类": "啤酒", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "听装", "包装材质": "", "包装数量": "12", "包装单位": "", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "12度", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「泰山原浆啤酒28天8度720ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "泰山原浆", "子品牌/系列": "", "品类": "啤酒", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "原浆", "认证/标准": "", 
       "特性1": "28天", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "720ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "8度", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「雪花啤酒勇闯天涯500ml*12听」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雪花", "子品牌/系列": "勇闯天涯", "品类": "啤酒", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "听装", "包装材质": "", "包装数量": "12", "包装单位": "听", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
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

async def periodic_save_cache(cache: Dict[str, Any]):
    while True:
        await asyncio.sleep(10)
        save_cache(cache)

# --- 后处理函数 ---
def post_process_beer(result, product_name):
    # 1. 包装数量清洗 (剔除非数字字符)
    pack_qty = result.get("包装数量", "")
    if pack_qty:
        # 仅保留数字
        digits = re.findall(r'\d+', str(pack_qty))
        if digits:
            # 假设最后一个数字是数量（例如 *12）或者直接取第一个
            result["包装数量"] = digits[-1]
        else:
            result["包装数量"] = "" 

    # 2. 品牌补全 (处理奥古特等情况)
    brand = result.get("品牌", "")
    sub_brand = result.get("子品牌/系列", "")
    
    # 如果没有品牌但有子品牌，将子品牌提升为品牌
    if not brand and sub_brand:
        # 这里可以加更严格的逻辑，比如只有在sub_brand在product_name开头时才提升
        result["品牌"] = sub_brand
        result["子品牌/系列"] = ""
        
    return result

# --- 核心处理 ---
async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict[str, Any], progress: ProgressMonitor, semaphore: asyncio.Semaphore, csv_writer=None):
    key = get_cache_key(item)
    if key in cache:
        await progress.update(1)
        return

    async with semaphore:
        product_name = item.get('product_name', item.get('name'))
        barcode = item['barcode']
        
        prompt = PROMPT_TEMPLATE.format(product_name=product_name, barcode=barcode)
        
        payload = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "stream": False,
            "response_format": {"type": "json_object"},
            "include_reasoning": False
        }
        
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        }

        retries = 3
        for attempt in range(retries):
            try:
                async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data["choices"][0]["message"]["content"]
                        try:
                            clean_content = content.replace("```json", "").replace("```", "").strip()
                            result = json.loads(clean_content)
                            
                            if post_process_beer:
                                result = post_process_beer(result, product_name)

                            cache[key] = result
                            
                            # 实时写入CSV
                            if csv_writer:
                                row = {
                                    "barcode": barcode,
                                    "product_name": product_name
                                }
                                for ch_key, en_key in FIELD_MAP.items():
                                    row[en_key] = result.get(ch_key, "")
                                csv_writer.writerow(row)
                            
                            break
                        except json.JSONDecodeError:
                            print(f"\n[Error] JSON解析失败 ({barcode}): {content[:50]}...")
                    elif response.status in [429, 503]:
                        wait_time = 1 + random.uniform(0, 1)
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        print(f"\n[API Error] {response.status} - {await response.text()}")
            except Exception as e:
                if attempt < retries - 1:
                    await asyncio.sleep(1)
        
        await progress.update(1)

async def main():
    # 读取输入
    items = []
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            all_items = list(reader)
            # 过滤类别 (仅处理国产啤酒)
            # 假设输入文件就是国产啤酒csv，所以不需额外过滤，或者如果需要可以加
            items = all_items
    except FileNotFoundError:
        print(f"错误: 找不到输入文件 {INPUT_FILE}")
        return

    print(f"共加载 {len(items)} 条数据")
    
    cache = load_cache()
    progress = ProgressMonitor(len(items))
    semaphore = asyncio.Semaphore(CONCURRENCY)
    
    # 准备实时写入
    file_mode = 'a' if os.path.exists(OUTPUT_FILE) else 'w'
    if not cache:
        file_mode = 'w'
        
    f_out = open(OUTPUT_FILE, file_mode, encoding='utf-8-sig', newline='', buffering=1)
    writer = csv.DictWriter(f_out, fieldnames=OUTPUT_HEADER)
    
    if file_mode == 'w':
        writer.writeheader()
        # 如果是覆盖模式但有缓存（异常情况），可以先写入缓存内容
        if cache:
             for item in items:
                key = get_cache_key(item)
                if key in cache:
                    res = cache[key]
                    row = {
                        "barcode": item['barcode'],
                        "product_name": item.get('product_name', item.get('name'))
                    }
                    for ch_key, en_key in FIELD_MAP.items():
                        row[en_key] = res.get(ch_key, "")
                    writer.writerow(row)

    
    connector = aiohttp.TCPConnector(limit=CONCURRENCY)
    async with aiohttp.ClientSession(connector=connector) as session:
        print(f"开始处理 (并发: {CONCURRENCY})...")
        
        tasks = []
        for item in items:
            tasks.append(process_item(session, item, cache, progress, semaphore, csv_writer=writer))
        
        save_task = asyncio.create_task(periodic_save_cache(cache))
        
        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            print(f"\n[Fatal Error] Main loop crashed: {e}")
        finally:
            save_task.cancel()
            f_out.close()
    
    save_cache(cache)
    print(f"\n完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
