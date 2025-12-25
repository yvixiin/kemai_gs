#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
方便米线/面制品NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 
1. 针对DeepSeek V3模型特性进行提示词优化
2. 采用单条高并发模式，提升处理速度
3. 针对方便面/米线/粉类特性进行优化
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
INPUT_FILE = "../category_csv/方便米线_面制品.csv"
OUTPUT_FILE = "ner_results_instant_noodles.csv"
CACHE_FILE = "ner_cache_instant_noodles.json"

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

# --- 优化后的提示词 (方便米线/面制品专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【方便米线/面制品】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心规则（必须严格遵守）：
1. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - 如果商品名称中没有对应信息，**必须留空**，**严禁编造**。

2. **属性归类与分离（优先填充主字段）**：
   - **[品牌]**：品牌名称。
     - 常见品牌：康师傅、统一、今麦郎、白象、农心、日清、公仔、五谷道场、白家陈记、阿宽、螺霸王、好欢螺、李子柒、莫小仙、拉面说、合味道、UFO、汤达人、华丰、龙丰、光华、金爵士、升元、思圆、顶大、裕昌、绿坝、天方、马老表、文玉、大同江、正麦、金紫阳。
     - **品牌粘连处理**：
       - “白家陈记” -> 品牌：“白家陈记”。
       - “日清UFO” -> 品牌：“日清”，子品牌：“UFO”。
       - “统一汤达人” -> 品牌：“统一”，子品牌：“汤达人”。
       - “光华粉丝馆” -> 品牌：“光华”，子品牌：“粉丝馆”。
   - **[子品牌/系列]**：产品系列名。
     - 常见系列：辛拉面、汤达人、UFO、巧面馆、来一桶、1桶半、1袋半、大食袋、大食桶、珍骨汤、大今野、手打鲜粉、安徽板面、弹面、香锅、小当家、合味道（若作为系列）、粉丝馆、三鲜伊面（若无更具体品类，伊面可作Category，三鲜作Flavor）、BIG（或BlG）。
   - **[品类]**：准确提取商品名称中的具体品类词。
     - 常见品类：方便面、拉面、炒面、拌面、乌冬面、刀削面、热干面、冷面、凉皮、面皮、米线、米粉、粉丝、酸辣粉、螺蛳粉、挂面、火鸡面、伊面、碗面、桶面、杯面。
     - **注意**：“面”、“粉”等单字若有更具体词（如“牛肉面”中的“面”不是品类，品类应为“方便面”或“面”，若原文有“方便面”优先提取；若只有“牛肉面”，品类可提“面”或结合上下文判断，但通常提取“方便面”若能确认为方便食品。**但在原文提取原则下，若原文只有“牛肉面”，品类提取“面”或留空，建议提取“面”**。修正：若原文是“红烧牛肉面”，品类可提取“面”。但更好的是提取“方便面”如果原文有。若原文无“方便面”，提取“面”或“桶面”中的“面”部分。**特别规则**：若标题含“面”、“粉”但无明确“方便面”字样，且为方便食品语境，可提取“面”、“粉”、“米线”等。
     - **特殊情况**：“桶面”、“杯面”、“碗面”通常指包装+品类。若原文只有“桶面”，品类可填“桶面”或“面”，包装类型填“桶”。建议品类填“面”，包装类型填“桶”。
     - **伊面处理**：“华丰三鲜伊面” -> 品牌：“华丰”，品类：“伊面”，口味：“三鲜”。
   - **[口味]**：口感或风味描述。
     - 常见口味：红烧牛肉、老坛酸菜、香辣、麻辣、海鲜、猪骨浓汤、酸辣、麻酱、牛肉、排骨、鸡面、火鸡、酸菜。
     - **提取规则**：提取具体的味道描述，如“红烧牛肉味”或“红烧牛肉”。
   - **[加工工艺]**：如“油炸”、“非油炸”、“手打”、“冻干”。
   - **[认证/标准]**：认证/标准，如清真。
   - **[特性1]** / **[特性2]** / **[特性3]**：主要的产品特性。
     - 常见：大食袋、迷你、免煮、速食。
   - **[功能1]** / **[功能2]** / **[功能3]**：功能，如充饥、代餐。
   - **[设计类型]**：设计类型。
   - **[套装/组合]**：
     - 常见：五连包、组合装、整箱、礼盒装。
   - **[包装类型]**：包装形态描述。
     - 常见：桶、碗、杯、袋、盒、箱。
     - 示例：“桶面” -> 包装类型：“桶”。“袋装” -> 包装类型：“袋”。
   - **[包装材质]**：如“塑料”、“纸桶”。
   - **[包装数量]**：表示打包数量。**必须剔除非数字字符**。
     - 示例：“*5”、“*24”、“/箱” -> “1”（若无具体数量）。
   - **[包装单位]**：如桶、袋、盒、箱。
   - **[规格]**：净含量（如105g, 120g）。
     - **重要**：只提取重量数值和单位，**必须剔除**包装单位（如“/桶”、“/碗”）和数量（如“*5”）。
     - 示例：“105g/桶” -> “105g”。“120g*5” -> “120g”。“1.3kg” -> “1.3kg”。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如学生、上班族。
   - **[场景]**：如夜宵、加班、旅行。
   - **[型号]**：通常留空。

3. **一词一用（严禁重复）**：
   - 确保每个词只被分配到一个最合适的字段。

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
def post_process_instant_noodles(result, product_name):
    # 1. 包装数量清洗
    pack_qty = result.get("包装数量", "")
    if pack_qty:
        digits = re.findall(r'\d+', str(pack_qty))
        if digits:
            result["包装数量"] = digits[-1]
        else:
            result["包装数量"] = "" 

    # 2. 包装类型推断
    # 如果包装类型为空，但标题包含“桶”、“袋”、“碗”、“杯”，可以尝试补充
    pack_type = result.get("包装类型", "")
    if not pack_type:
        if "桶" in product_name:
            result["包装类型"] = "桶"
        elif "袋" in product_name:
            result["包装类型"] = "袋"
        elif "碗" in product_name:
            result["包装类型"] = "碗"
        elif "杯" in product_name:
            result["包装类型"] = "杯"
        elif "盒" in product_name:
            result["包装类型"] = "盒"

    # 3. 品牌/子品牌修正
    brand = result.get("品牌", "")
    sub_brand = result.get("子品牌/系列", "")
    if not brand and sub_brand:
        # 若无品牌但有子品牌，尝试将子品牌作为品牌（如“辛拉面”有时被单独作为品牌提及，但其实是农心旗下）
        # 这里保守一点，不轻易提升，除非是特定几个强子品牌
        pass
    
    # 4. 规格清洗 (强制剔除 /桶, /碗, *5 等)
    spec = result.get("规格", "")
    if spec:
        # 匹配常见的重量/体积格式：数字 + (g|kg|ml|L)
        # 忽略大小写
        match = re.search(r'(\d+(?:\.\d+)?)\s*(g|kg|ml|l)', spec, re.IGNORECASE)
        if match:
            # 只保留匹配到的部分
            result["规格"] = f"{match.group(1)}{match.group(2)}"
        else:
            # 如果不匹配标准格式，尝试去除常见的干扰词
            clean_spec = re.sub(r'[\*×xX]\d+', '', spec)  # 去除 *5, x5
            clean_spec = re.sub(r'[/\\][^\d]+', '', clean_spec) # 去除 /桶, /碗
            result["规格"] = clean_spec.strip()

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
                            
                            if post_process_instant_noodles:
                                result = post_process_instant_noodles(result, product_name)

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
