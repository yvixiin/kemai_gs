#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
冰淇淋/棒冰NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "../category_csv/冰淇淋.csv"
OUTPUT_FILE = "ner_results_ice_cream.csv"
CACHE_FILE = "ner_cache_ice_cream.json"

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

# --- 优化后的提示词 (冰淇淋/棒冰专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【冰淇淋/棒冰】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心规则（必须严格遵守）：
1. **原文提取**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。

2. **完整性原则（防止遗漏）**：
   - 标题中所有具有描述性的词汇（品牌、口味、特性、规格等）都**必须**被提取到对应字段。
   - **严禁丢弃**任何有效信息。若遇到开头的不明词汇，**必须**优先视为[品牌]。

3. **属性归类与分离（优先填充主字段）**：
   - **[品牌]**：品牌名称。
     - **最高优先级**：必须优先识别品牌。若遇到未知或模糊的词，只要它们出现在品牌位置（通常是开头），**必须**归为[品牌]。
     - 常见品牌：伊利、蒙牛、五丰、和路雪、雀巢、哈根达斯、八喜、光明、德氏、中街、美伦、美佳乐、顶喜、冰星、御冰坊、八亿牧场、宏宝莱、天冰、奥雪、钟薛高。

   - **[子品牌/系列]**：产品系列名。
       - 常见：巧乐兹、苦咖啡、绿色心情、可爱多、梦龙、甄稀、随变、冰工厂、牧场、上口爱、五羊牌、爽一族、老冰棍、小布丁、火炬、小雪生、奶提子、麦酷狮、绿舌头、黑椰壳、粤新意、小样、萌小彩、果然好吃、方糕、大脚板、妙趣、花生大少、黑森林、功夫豆。
       - **组合处理**：
         - “伊利妙趣小雪生” -> 品牌：“伊利”，子品牌：“妙趣”，系列：“小雪生”（归入[子品牌/系列]）。
         - “五丰上口爱乌龙芒芒” -> 品牌：“五丰”，子品牌：“上口爱”，系列：“乌龙芒芒”（归入[子品牌/系列]）。
         - “伊士劳黑森林巧克力脆皮雪糕” -> 品牌：“伊士劳”，子品牌：“黑森林”，品类：“雪糕”，口味：“巧克力”，加工工艺：“脆皮”。
         - “伊利牧场小布丁” -> 品牌：“伊利”，子品牌：“牧场”，系列：“小布丁”（归入[子品牌/系列]）。

     - **[品类]**：
       - 常见：冰淇淋、雪糕、冰棒、棒冰、甜筒、脆筒、冰棍、雪泥、冰片、大脚板、冰激凌。

     - **[口味1]** / **[口味2]** / **[口味3]**：
       - 常见：香草、巧克力、草莓、抹茶、牛奶、芒果、哈密瓜、绿豆、红豆、蓝莓、葡萄、山楂、蜜桃、苹果、椰子、香芋、提子、乌龙、咖啡、朗姆酒、糯米、花生、竹香、红豆沙、巧丝绒。
       - **注意**：如果出现多种口味描述，依次填入。
         - **示例**：“祐康功夫豆红豆沙雪糕竹香味” -> 口味1：“红豆沙”，口味2：“竹香味”。

     - **[加工工艺]**：
       - 常见：脆皮、夹心、涂层。
     - **[认证/标准]**：认证/标准，如有机认证。
     - **[特性1]** / **[特性2]** / **[特性3]**：主要的产品特性。
       - 常见：低糖、低脂、纯正、经典、清爽、清型、优级、特级、精制、加钙、果肉、真果粒、大板。
     - **[功能1]** / **[功能2]** / **[功能3]**：功能，如解暑。
     - **[设计类型]**：设计类型。
     - **[套装/组合]**：
       - 常见：家庭装、组合装。
     - **[包装类型]**：
       - 常见：杯、盒、箱、袋、支、根、桶。
     - **[包装材质]**：如“塑料”、“纸盒”。
     - **[包装数量]**：表示打包数量。**必须剔除非数字字符**。
       - 示例：“*10”、“*5” -> “10”、“5”。
     - **[包装单位]**：如袋、箱、桶、支、根。
     - **[规格]**：净含量。
       - 示例：“70g”、“90g”、“48g”。
     - **[容量]**：通常留空。
     - **[尺寸]**：通常留空。
     - **[颜色]**：通常留空。
     - **[材质]**：通常留空。
     - **[产地]**：产地。
     - **[等级]**：通常留空。
     - **[纯度]**：通常留空。
     - **[适用人群/对象]**：如儿童。
     - **[场景]**：如家庭、休闲。
     - **[型号]**：通常留空。

4. **一词一用（严禁重复）**：
   - 确保每个词只被分配到一个最合适的字段。

5. **完整性覆盖（防丢失）**：
   - 所有提取的字段值拼接起来（加上必要的连接词）应能还原商品名称的主体部分。
   - 请自我检查：**提取后剩余的词是否包含重要信息？**如果有，请重新分配到合适的字段。
   - **不确定性处理**：遇到不确定的词汇，不要直接丢弃，应尝试归入字段（如[特性]）。

参考示例（Few-Shot Examples）：
1. 「祐康功夫豆红豆沙雪糕竹香味80g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "祐康", "子品牌/系列": "功夫豆", "品类": "雪糕", 
       "口味1": "红豆沙", "口味2": "竹香味", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "80g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

2. 「伊利老冰棍棒冰70g」 
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "伊利", "子品牌/系列": "老冰棍", "品类": "棒冰", 
       "口味1": "", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "70g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

3. 「德氏巧克力大板雪糕70g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "德氏", "子品牌/系列": "", "品类": "雪糕", 
       "口味1": "巧克力", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "大板", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "70g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
       "产地": "", "等级": "", "纯度": "", "适用人群/对象": "", "场景": "", "型号": ""
   }}

4. 「伊利巧乐兹经典巧丝绒雪糕70g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "伊利", "子品牌/系列": "巧乐兹", "品类": "雪糕", 
       "口味1": "巧丝绒", "口味2": "", "口味3": "", 
       "加工工艺": "", "认证/标准": "", 
       "特性1": "经典", "特性2": "", "特性3": "", 
       "功能1": "", "功能2": "", "功能3": "", 
       "设计类型": "", "套装/组合": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
       "规格": "70g", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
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
