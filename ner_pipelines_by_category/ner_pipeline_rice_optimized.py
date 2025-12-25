#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
大米商品名称NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 
1. 针对DeepSeek V3模型特性进行提示词优化
2. 采用单条高并发模式，提升处理速度
3. 解决子品牌/品类粘连问题
4. 解决品牌"牌"字丢失问题
5. 增强特殊属性的提取
"""

import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
import random
from typing import Dict, List, Any

# --- 用户指定配置 ---
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# --- 运行配置 ---
CONCURRENCY = 15      # 并发请求数 (提高并发以提升速度)
INPUT_FILE = "../category_csv/大米.csv"
OUTPUT_FILE = "ner_results_rice_optimized.csv"
CACHE_FILE = "ner_cache_rice_optimized.json"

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
            # 每5个更新一次打印，减少IO
            if self.processed % 5 == 0 or self.processed == self.total:
                print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

# --- 优化后的提示词 (单条模式) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【米】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心规则（必须严格遵守）：
1. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - 如果商品名称中没有对应信息，**必须留空**，**严禁编造**。

2. **属性归类与分离（优先填充主字段）**：
   - **[品牌]**：品牌名称。
     - **最高优先级**：必须优先识别品牌。若遇到未知或模糊的词（如“长乐”、“宜兴”），只要它们出现在品牌位置（通常是开头），**必须**归为[品牌]，哪怕它们也是地名。**宁可错判为品牌，不可漏判导致品牌为空**。
     - **[品牌]**：品牌名称。**注意：**若出现“稻花香”、“马坝”、“温汤香”、“绿亿香”、“鄱阳湖”、“寒育”、“山信”、“牌可赞”、“美心”、“高峰”、“红枫”、“仙源”、“长乐”、“宜兴”等名称，应优先视为**[品牌]**。
     - **品牌与产地冲突**：若出现“长乐”、“宜兴”等既可能是产地也可能是品牌的词，且该词位于商品名称开头或作为主要标识出现，**优先将其识别为[品牌]**，除非有明确证据表明其仅指产地（如“产自长乐”）。
       - 示例：“长乐丁优米” -> 品牌：“长乐”，品类：“丁优米”。
       - 示例：“宜兴新粒精品大米” -> 品牌：“宜兴”，子品牌：“新粒”，品类：“大米”。
     - **品牌粘连分离**：
       - “高峰小二郎” -> 品牌：“高峰”，子品牌/系列：“小二郎”。
       - “水灵大自然” -> 品牌：“水灵”，子品牌/系列：“大自然”。
       - “仙源恒泰” -> 品牌：“仙源”，子品牌/系列：“恒泰”。
     - **品牌后缀处理**：保留“保保大米”中的“大米”。
     - **特殊品牌识别**：
       - “美心”为品牌（如“美心正宗虾仔米”，品牌：“美心”，品类：“虾仔米”）。
       - “红枫”为品牌（如“红枫东北优质米”，品牌：“红枫”，产地：“东北”，品类：“优质米”）。
   - **[企业]**：企业名称。
   - **[子品牌/系列]**：产品系列名。
     - **典型子品牌**：“秋田小町”、“长粒香”、“香丝苗”、“小二郎”、“虾仔”（若“虾仔米”未被识别为品类）、“恒泰”、“新粒”。
     - 示例：
       - “寒育长粒香大米” -> 品牌：“寒育”，子品牌/系列：“长粒香”，品类：“大米”。
       - “山信香丝苗大米” -> 品牌：“山信”，子品牌/系列：“香丝苗”，品类：“大米”。
       - “秋田小町”应归为[子品牌/系列]。
   - **[品类]**：准确提取商品名称中的具体品类词。
     - **包含“大米”的处理**：若商品名明确包含“大米”且无其他更具体的后缀（如“丝苗米”），归为“大米”。
     - **特殊品类**：“虾仔米”、“贡米”、“桥米”、“小町米”（若作为品类后缀）。
     - **一致性要求**：“美心虾仔米”与“美心正宗虾仔米”应保持一致，品类均为“虾仔米”。
   - **[产地]**：明确的地理产地（如“五常”、“东北”、“泰国”、“虾塘”）。
   - **[等级]**：出现“一级”、“二级”、“特级”等等级词时，**必须**放入[等级]字段。
   - **[加工工艺]**：如“抛光”、“免洗”。
   - **[认证/标准]**：认证/标准，如有机、绿色食品、地标产品。
   - **[特性1]** / **[特性2]** / **[特性3]**：(如有多个特性，依次填入)
     - 主要的产品特性。
     - 常见：长粒、圆粒、香米、珍珠米、富硒、晚灿。
   - **[口味1]** / **[口味2]** / **[口味3]**：
     - **严禁填入**。大米属于食品类，但通常无具体口味（除非是调味米），一般只有香型（如茉莉香、稻花香），这些应填入[特性]字段。
   - **[场景]**：如“家庭装”、“旅行装”、“餐饮装”。
   - **[型号]**：如“FS928”。

3. **包装与规格**：
   - **[包装类型]**：包装形态描述，通常带“装”字。
     - 示例：“罐装”、“听装”、“袋装”、“盒装”、“真空装”、“礼盒装”。
   - **[包装材质]**：如“塑料”。
   - **[包装数量]**：表示打包数量。如“*12”、“x6”。
   - **[包装单位]**：量词单位。如“桶”、“瓶”、“袋”、“罐”、“包”、“盒”。
   - **[规格]**：净含量/重量/体积（如“12g”、“50g”、“5L”、“5kg”、“500g”）。**必须**填入[规格]。
   - **[容量]**：如“1TB”、“300mAh”等（存储/电池容量）。**食品类通常严禁使用，除非是相关设备**。
   - **[尺寸]**：如“160mm×200mm”。
   - **[颜色]**：如“雅川青”、“黑色”、“白色”。
   - **[材质]**：如“纯棉”、“不锈钢”、“塑料”。

4. **一词一用（严禁重复）**：
   - 禁止同一关键词在多个字段重复出现。
   - 确保每个词只被分配到一个最合适的字段。

5. **完整性覆盖（防丢失）**：
   - 理想情况下，所有提取的字段值拼接起来（加上必要的连接词）应能还原商品名称的主体部分。
   - 请自我检查：**提取后剩余的词是否包含重要信息？**如果有，请重新分配到合适的字段。

参考示例：
1. 「十月稻田东北大米5kg」
{{"企业": "", "品牌": "十月稻田", "子品牌/系列": "", "品类": "大米", "口味1": "", "口味2": "", "口味3": "", "加工工艺": "", "认证/标准": "", "特性1": "", "特性2": "", "特性3": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", "规格": "5kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "东北", "等级": "", "场景": "", "型号": ""}}

2. 「柴火大院盘锦大米10kg」
{{"企业": "", "品牌": "柴火大院", "子品牌/系列": "", "品类": "大米", "口味1": "", "口味2": "", "口味3": "", "加工工艺": "", "认证/标准": "", "特性1": "", "特性2": "", "特性3": "", "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", "规格": "10kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "盘锦", "等级": "", "场景": "", "型号": ""}}

3. 「五常稻花香大米礼盒装5kg*2」
{{"企业": "", "品牌": "稻花香", "子品牌/系列": "", "品类": "大米", "口味1": "", "口味2": "", "口味3": "", "加工工艺": "", "认证/标准": "", "特性1": "", "特性2": "", "特性3": "", "包装类型": "礼盒装", "包装材质": "", "包装数量": "2", "包装单位": "", "规格": "5kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "五常", "等级": "", "场景": "", "型号": ""}}

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", 
    "口味1": "", "口味2": "", "口味3": "", 
    "加工工艺": "", "认证/标准": "", 
    "特性1": "", "特性2": "", "特性3": "", 
    "包装类型": "", "包装材质": "", "包装数量": "", "包装单位": "", 
    "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "场景": "", "型号": ""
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
    "场景": "scene",
    "型号": "model"
}

OUTPUT_HEADER = ["barcode", "product_name"] + list(FIELD_MAP.values())

# --- 缓存管理 ---
def get_cache_key(item: Dict) -> str:
    b = str(item.get('barcode', '')).strip()
    n = str(item.get('product_name', '')).strip() # 注意：csv中列名可能是 product_name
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
def post_process_food(result, product_name):
    # 1. 等级清洗
    grade_keywords = ["一级", "二级", "三级", "特级"]
    current_grade = result.get("等级", "")
    
    for field in ["功能特性", "附加功能特性"]:
        attr = result.get(field, "")
        for kw in grade_keywords:
            if kw in attr:
                if not current_grade:
                    result["等级"] = kw
                    current_grade = kw
                result[field] = attr.replace(kw, "").strip()

    # 2. 品牌补全
    brand = result.get("品牌", "")
    sub_brand = result.get("子品牌/系列", "")
    if not brand and sub_brand:
        if product_name.startswith(sub_brand):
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
                            
                            if post_process_food:
                                result = post_process_food(result, product_name)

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
            # 过滤类别 (仅处理大米)
            # 假设输入文件就是大米csv，所以不需额外过滤，或者如果需要可以加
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
