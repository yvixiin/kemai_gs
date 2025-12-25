#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
含乳/蛋白/谷物饮料NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 
1. 针对DeepSeek V3模型特性进行提示词优化
2. 采用单条高并发模式，提升处理速度
3. 针对含乳/蛋白/谷物饮料类特性进行优化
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
INPUT_FILE = "../category_csv/含乳_蛋白_谷物饮料.csv"
OUTPUT_FILE = "ner_results_dairy_drinks.csv"
CACHE_FILE = "ner_cache_dairy_drinks.json"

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

# --- 优化后的提示词 (含乳/蛋白/谷物饮料专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【含乳/蛋白/谷物饮料】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心规则（必须严格遵守）：
1. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - 如果商品名称中没有对应信息，**必须留空**，**严禁编造**。

2. **属性归类与分离（优先填充主字段）**：
   - **[品牌]**：品牌名称。
     - **最高优先级**：必须优先识别品牌。若遇到未知或模糊的词，只要它们出现在品牌位置（通常是开头），**必须**归为[品牌]。
     - 常见品牌：伊利、蒙牛、光明、三元、君乐宝、味全、养乐多、旺旺、娃哈哈、达利园、银鹭、露露、椰树、维他奶、豆本豆、六个核桃、承德露露、维维、南方黑芝麻、燕塘、风行、李子园、均瑶、味动力、津威、唯怡、辉山、天润、西域春、晨光、卫岗、菊乐、认养一头牛、安慕希、纯甄、莫斯利安、特仑苏、金典、QQ星、优酸乳、酸酸乳、O泡、营养快线、爽歪歪、AD钙奶、吾尚、小洋人、李子园、好益多、界界乐、一鸣、新希望、天友、华山牧、夏进、祁牧、庄园牧场、麦趣尔、花园、南国、春光、欢乐家、植选、oatly、奥麦星球、养元、养元智汇。
     - **新增品牌库**：一见钟情、营优、你好椰、米禄、醇益乳、耶气满满、可漾、椰、啡尝不可、有气、米奇、轻上、刮畅、不止夏天、高山青草奶。
     - **品牌粘连处理**：
       - “养元六个核桃核桃乳” -> 品牌：“养元”，子品牌：“六个核桃”，品类：“核桃乳”。
       - “养元智汇养生六个核桃” -> 品牌：“养元”或“养元智汇”，子品牌：“六个核桃”。

   - **[子品牌/系列]**：产品系列名。
     - 常见系列：安慕希、纯甄、莫斯利安、特仑苏、金典、QQ星、优酸乳、酸酸乳、O泡、营养快线、爽歪歪、AD钙奶、优益C、畅轻、冠益乳、每益添、谷粒多

   - **[品类]**：准确提取商品名称中的具体品类词。
     - **重要规则：品类必须是纯粹的名词，严禁包含修饰词（如口味、材质、工艺、功能特性）。**
     - **互斥性原则**：如果一个词（如“草莓”）已经被识别为[口味]，它**绝不能**再出现在[品类]中。
     - 常见品类：牛奶、酸奶、乳酸菌饮品、豆奶、豆浆、核桃乳、椰子水、椰汁、椰子汁、燕麦奶、复合蛋白饮料、含乳饮料、果奶、早餐奶、核桃奶、调制乳、发酵乳、灭菌乳、风味酸乳、复原乳、植物蛋白饮料、谷物饮料、杏仁奶、花生奶、豆乳。

   - **[口味1]** / **[口味2]** / **[口味3]**：口感或风味描述。
     - 常见口味：原味、水果、草莓、甜橙、哈密瓜、蓝莓、红枣、核桃、麦香、巧克力、香蕉、芦荟、燕麦、芝士、黄桃、芒果、苹果、水蜜桃、葡萄、百香果、蔓越莓、玫瑰。
     - **注意**：如果出现多种口味描述，依次填入。

   - **[加工工艺]**：“发酵”、“灭菌”、“巴氏杀菌”、“生榨”、“鲜榨”、“研磨”、“烘焙”、“非油炸”（针对谷物）、“低温”、“常温”。
   
   - **[认证/标准]**：认证/标准，如有机认证。

   - **[特性1]** / **[特性2]** / **[特性3]**：主要的产品特性。
     - 常见：低脂、脱脂、全脂、高钙、益生菌、0脂肪、0蔗糖、低糖、无糖、有机、A2、娟姗、水牛、羊奶、植物蛋白、维E、铁锌钙、早餐、休闲、儿童、老年、代餐、高蛋白、低卡、无添加、纯天然、鲜、精品型、紫标、绿标、金标、红标、蓝标。

   - **[功能1]** / **[功能2]** / **[功能3]**：功能，如补钙。

   - **[设计类型]**：设计类型。

   - **[套装/组合]**：
     - 常见：礼盒、礼包、组合装。

   - **[包装类型]**：包装形态描述。
     - 常见：袋、盒、箱、桶、罐、瓶、利乐包、利乐枕、百利包、礼盒、塑封、排。
     - 示例：“袋装” -> 包装类型：“袋”。
   
   - **[包装材质]**：如“塑料”、“纸盒”、“玻璃瓶”。

   - **[包装数量]**：表示打包数量。**必须剔除非数字字符**。
     - 示例：“*12”、“*24”、“24盒” -> “24”。

   - **[包装单位]**：如袋、盒、箱、桶、瓶。

   - **[规格]**：净含量（如250ml, 1L）。
     - **重要**：只提取重量/体积数值和单位，**必须剔除**包装单位（如“/袋”、“/盒”、“/桶”）和数量（如“*5”、“*24”）。
     - 示例：“250ml/盒” -> “250ml”。“250ml*24” -> “250ml”。
   
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如儿童、老年人。
   - **[场景]**：如早餐。
   - **[型号]**：通常留空。

3. **一词一用（严禁重复）**：
   - 确保每个词只被分配到一个最合适的字段。

4. **完整性覆盖（防丢失）**：
   - 所有提取的字段值拼接起来（加上必要的连接词）一定要能还原商品名称的主体部分。
   - 请自我检查：**提取后剩余的词是否包含重要信息？**如果有，一定要重新分配到对应合适的字段。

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
    
