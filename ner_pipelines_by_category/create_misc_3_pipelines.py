import os

# Template with special placeholders to avoid f-string conflicts
TEMPLATE = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
__CATEGORY_NAME__NER识别 - DeepSeek V3 优化版 (高并发单条模式)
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
INPUT_FILE = "test___FILE_SUFFIX__.csv"
OUTPUT_FILE = "ner_results___FILE_SUFFIX__.csv"
CACHE_FILE = "ner_cache___FILE_SUFFIX__.json"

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

# --- 优化后的提示词 (__CATEGORY_NAME__专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【__CATEGORY_NAME__】类商品标题进行NER识别，严格提取关键属性。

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
   - **核心冲突规避**：如果“芒果”、“草莓”等词汇已经是 **[品类]**（如“芒果干”）的一部分，则 **严禁** 再将其单独提取为 **[口味]**。

3. **保持完整语义（避免拆分）**：
   - 提取时应保持词汇的语义完整性，避免将一个完整的概念拆分成无关的碎片。

4. **原文提取**：
   - 所有提取的内容必须是标题中原有的词汇，禁止无中生有。

字段定义与优先级：
   - **[品牌]**：品牌名称（优先识别）。
     - 常见：__BRANDS__。
   - **[子品牌/系列]**：产品系列名。
     - 常见：__SUB_BRANDS__。
   - **[品类]**：核心产品形态。
     - 常见：__CATEGORIES__。
   - **[口味]**：**指具体风味描述**。
     - 常见：__FLAVORS__。
   - **[附加口味]**：
     - 如果标题中包含多个口味描述，将**第一个**填入[口味]，**其余所有**填入此处（用|分隔）。
   - **[加工工艺]**：
     - 常见：__PROCESSES__。
   - **[功能特性]**：**指第一个被识别到的功能属性**。
     - 常见：__ATTRIBUTES__。
   - **[附加功能特性]**：
     - 如果标题中包含多个功能特性描述，将**第一个**填入[功能特性]，**其余所有**填入此处（用|分隔）。
     - 常见：__EXTRA_ATTRIBUTES__。
   - **[包装类型]**：如袋装、罐装、盒装、桶装、瓶装。
   - **[包装数量]**：如*2、x3、100g*3、整箱、5袋、2罐。
__FIELD_DEFINITIONS__

参考示例（Few-Shot）：
__FEW_SHOTS__

请返回单个JSON对象：
{{
    "id": "{barcode}",
    "企业": "", "品牌": "", "子品牌/系列": "", "品类": "", "口味": "", "附加口味": "", 
    "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", 
    "包装单位": "", "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", 
    "产地": "", "等级": "", "场景": "", "型号": ""
}}
"""

# 字段映射
FIELD_MAP = {
    "企业": "enterprise",
    "品牌": "brand",
    "子品牌/系列": "sub_brand",
    "品类": "category",
    "口味": "flavor",
    "附加口味": "extra_flavor",
    "加工工艺": "process",
    "功能特性": "attribute",
    "附加功能特性": "extra_attribute",
    "包装类型": "pack_type",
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
'''

CONFIGS = [
    {
        "file_suffix": "other_instant_drinks",
        "category_name": "其他冲调食品",
        "brands": "南方、智力、阿华田、雀巢、立顿、香飘飘、维维、西麦、桂格、五谷磨房",
        "sub_brands": "黑芝麻、核桃粉、藕粉",
        "categories": "冲调粉、即食粉、营养粉、代餐粉、藕粉、芝麻糊、核桃粉、豆奶粉、姜茶",
        "flavors": "原味、甜味、无糖、红枣、核桃、黑芝麻、牛奶",
        "processes": "研磨、速溶、即食",
        "attributes": "营养、早餐、代餐、即食、饱腹、养生、无添加、低糖",
        "extra_attributes": "袋装、罐装、盒装、礼盒装、独立包装",
        "few_shots": """1. 「智力黑芝麻糊600g袋装早餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "智力", "子品牌/系列": "", "品类": "芝麻糊", "口味": "黑芝麻", "附加口味": "", 
       "加工工艺": "", "功能特性": "早餐", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "600g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "早餐", "型号": ""
   }}

2. 「李子柒桂花坚果藕粉350g罐装代餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "李子柒", "子品牌/系列": "", "品类": "藕粉", "口味": "桂花|坚果", "附加口味": "", 
       "加工工艺": "", "功能特性": "代餐", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "350g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "yellow_rice_wine",
        "category_name": "黄酒_米酒_滋补酒",
        "brands": "古越龙山、会稽山、塔牌、女儿红、沙洲优黄、石库门、劲酒、张裕、致中和",
        "sub_brands": "花雕、加饭、善酿、元红、封缸",
        "categories": "黄酒、米酒、糯米酒、料酒、滋补酒、药酒、保健酒、花雕酒",
        "flavors": "半干、半甜、干型、甜型、原味、桂花",
        "processes": "酿造、陈酿、窖藏、手工",
        "attributes": "养生、保健、烹饪、佐餐、送礼、陈年、三年陈、五年陈、八年陈、十年陈",
        "extra_attributes": "瓶装、坛装、壶装、礼盒装、整箱",
        "few_shots": """1. 「古越龙山三年陈花雕酒500ml*12瓶整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "古越龙山", "子品牌/系列": "", "品类": "花雕酒", "口味": "", "附加口味": "", 
       "加工工艺": "陈酿", "功能特性": "三年陈", "附加功能特性": "整箱", "包装类型": "瓶装", "包装数量": "12", "包装单位": "瓶", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「劲酒中国劲酒125ml小瓶装保健酒」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "劲酒", "子品牌/系列": "中国劲酒", "品类": "保健酒", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "保健", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "125ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "premixed_other_alcohol",
        "category_name": "预调酒_其他酒",
        "brands": "RIO、锐澳、梅见、俏雅、三得利、杰克丹尼、百加得、绝对伏特加、野格",
        "sub_brands": "微醺、强爽、清爽",
        "categories": "预调酒、鸡尾酒、果酒、梅酒、伏特加、威士忌、白兰地、朗姆酒、金酒、利口酒",
        "flavors": "水蜜桃、葡萄、柠檬、西柚、草莓、乳酸菌、青梅、原味",
        "processes": "调配、蒸馏、发酵",
        "attributes": "微醺、低度、即饮、聚会、休闲、高度、烈酒",
        "extra_attributes": "罐装、瓶装、组合装、礼盒装",
        "few_shots": """1. 「RIO锐澳微醺白桃味鸡尾酒330ml罐装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "RIO", "子品牌/系列": "微醺", "品类": "鸡尾酒", "口味": "白桃味", "附加口味": "", 
       "加工工艺": "", "功能特性": "微醺", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "330ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "聚会", "型号": ""
   }}

2. 「梅见青梅酒12度330ml果酒佐餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "梅见", "子品牌/系列": "", "品类": "青梅酒", "口味": "青梅", "附加口味": "", 
       "加工工艺": "", "功能特性": "佐餐", "附加功能特性": "12度", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "330ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "fruit_vegetable_juice",
        "category_name": "纯果蔬汁饮料",
        "brands": "汇源、农夫果园、味全、纯果乐、都乐、椰树、美汁源、统一、康师傅、信远斋",
        "sub_brands": "每日C、果粒橙、鲜果",
        "categories": "果汁、蔬菜汁、果蔬汁、椰汁、橙汁、苹果汁、葡萄汁、桃汁、芒果汁、番茄汁",
        "flavors": "橙味、苹果味、葡萄味、桃味、芒果味、混合果味、原味",
        "processes": "NFC、FC、冷压、鲜榨、浓缩还原",
        "attributes": "100%、纯天然、无添加、富含维生素、解渴、佐餐、健康",
        "extra_attributes": "盒装、瓶装、罐装、整箱、大包装",
        "few_shots": """1. 「汇源100%橙汁1L盒装健康早餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "汇源", "子品牌/系列": "", "品类": "橙汁", "口味": "橙味", "附加口味": "", 
       "加工工艺": "浓缩还原", "功能特性": "100%|健康", "附加功能特性": "早餐", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "1L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "早餐", "型号": ""
   }}

2. 「农夫果园混合果蔬汁500ml*15瓶整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "农夫果园", "子品牌/系列": "", "品类": "果蔬汁", "口味": "混合果蔬", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "整箱", "包装类型": "瓶装", "包装数量": "15", "包装单位": "瓶", 
       "规格": "500ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "coffee",
        "category_name": "咖啡",
        "brands": "雀巢、星巴克、三顿半、永璞、瑞幸、隅田川、G7、麦斯威尔、悠诗诗、AGF",
        "sub_brands": "金牌、多趣酷思、超即溶",
        "categories": "速溶咖啡、咖啡豆、挂耳咖啡、咖啡液、胶囊咖啡、白咖啡、黑咖啡、拿铁、摩卡、美式",
        "flavors": "原味、微糖、无糖、特浓、奶香、榛果、焦糖、香草",
        "processes": "冻干、烘焙、研磨、冷萃、现磨",
        "attributes": "提神、即溶、便携、无蔗糖、低脂、浓郁、香醇",
        "extra_attributes": "盒装、罐装、袋装、条装、瓶装、礼盒装",
        "few_shots": """1. 「雀巢1+2原味速溶咖啡15g*100条整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雀巢", "子品牌/系列": "1+2", "品类": "速溶咖啡", "口味": "原味", "附加口味": "", 
       "加工工艺": "速溶", "功能特性": "提神", "附加功能特性": "整箱|100条", "包装类型": "条装", "包装数量": "100", "包装单位": "条", 
       "规格": "15g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「三顿半超即溶精品咖啡24颗混合装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "三顿半", "子品牌/系列": "", "品类": "咖啡", "口味": "混合口味", "附加口味": "", 
       "加工工艺": "超即溶", "功能特性": "精品", "附加功能特性": "24颗", "包装类型": "盒装", "包装数量": "24", "包装单位": "颗", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "infant_milk_powder",
        "category_name": "婴幼儿奶粉",
        "brands": "爱他美、诺优能、飞鹤、金领冠、惠氏、美素佳儿、雅培、合生元、君乐宝、贝因美",
        "sub_brands": "卓萃、星飞帆、启赋、皇家、菁挚",
        "categories": "婴幼儿奶粉、配方奶粉、羊奶粉、特医奶粉、早产儿奶粉、腹泻奶粉",
        "flavors": "原味、香草味",
        "processes": "干湿复合、喷粉",
        "attributes": "1段、2段、3段、4段、有机、HMO、OPO、益生菌、水解蛋白、防过敏、易吸收、增强免疫",
        "extra_attributes": "罐装、盒装、袋装、整箱",
        "few_shots": """1. 「爱他美卓萃3段幼儿配方奶粉900g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "爱他美", "子品牌/系列": "卓萃", "品类": "配方奶粉", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "3段", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "900g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「飞鹤星飞帆1段婴儿配方奶粉700gOPO」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "飞鹤", "子品牌/系列": "星飞帆", "品类": "配方奶粉", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "1段|OPO", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "700g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "cling_film_bags",
        "category_name": "保鲜膜_袋",
        "brands": "妙洁、克林莱、美丽雅、茶花、洁成、旭包鲜、佳能、心相印",
        "sub_brands": "",
        "categories": "保鲜膜、保鲜袋、密实袋、自封袋、背心袋、垃圾袋、食品袋",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "PE、PVC、PVDC、微波炉可用、耐高温、加厚、断点式、抽取式、食品级、双重锁鲜",
        "extra_attributes": "卷装、盒装、袋装、大号、中号、小号、组合装",
        "few_shots": """1. 「妙洁PE保鲜膜30cm*50m食品级」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "妙洁", "子品牌/系列": "", "品类": "保鲜膜", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "食品级", "附加功能特性": "PE", "包装类型": "卷装", "包装数量": "", "包装单位": "", 
       "规格": "30cm*50m", "容量": "", "尺寸": "30cm*50m", "颜色": "", "材质": "PE", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「克林莱抽取式保鲜袋中号100只装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "克林莱", "子品牌/系列": "", "品类": "保鲜袋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "抽取式", "附加功能特性": "中号", "包装类型": "盒装", "包装数量": "100", "包装单位": "只", 
       "规格": "", "容量": "", "尺寸": "中号", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "personal_care_appliances",
        "category_name": "个人护理电器",
        "brands": "飞利浦、戴森、松下、博朗、飞科、小米、素士、欧乐B、雷明登、康夫",
        "sub_brands": "",
        "categories": "剃须刀、电吹风、电动牙刷、理发器、洁面仪、美容仪、卷发棒、直发器、按摩仪",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "电动、充电式、便携、水洗、负离子、恒温、声波、旋转式、往复式、智能、多功能",
        "extra_attributes": "礼盒装、套装、旅行装",
        "few_shots": """1. 「飞利浦电动剃须刀S1000全身水洗」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "飞利浦", "子品牌/系列": "", "品类": "剃须刀", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "电动|全身水洗", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": "S1000"
   }}

2. 「戴森吹风机HD08紫红色负离子护发」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "戴森", "子品牌/系列": "", "品类": "吹风机", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "负离子|护发", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "紫红色", "材质": "", "产地": "", "等级": "", "场景": "", "型号": "HD08"
   }}"""
    },
    {
        "file_suffix": "towels",
        "category_name": "毛巾",
        "brands": "洁丽雅、金号、三利、孚日、全棉时代、南极人、网易严选、无印良品",
        "sub_brands": "",
        "categories": "毛巾、浴巾、方巾、面巾、干发帽、澡巾",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "提花、绣花、印花、割绒",
        "attributes": "纯棉、吸水、速干、抗菌、柔软、加厚、不掉毛、A类、儿童、成人",
        "extra_attributes": "条装、盒装、礼盒装、组合装、家庭装",
        "few_shots": """1. 「洁丽雅纯棉毛巾3条装吸水柔软」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "洁丽雅", "子品牌/系列": "", "品类": "毛巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "吸水|柔软", "附加功能特性": "3条装", "包装类型": "袋装", "包装数量": "3", "包装单位": "条", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "纯棉", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「全棉时代纯棉纱布浴巾70*140cm儿童」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "全棉时代", "子品牌/系列": "", "品类": "浴巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "儿童", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "70*140cm", "容量": "", "尺寸": "70*140cm", "颜色": "", "材质": "纯棉纱布", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "leisure_instant_drinks",
        "category_name": "休闲冲泡饮品",
        "brands": "香飘飘、立顿、优乐美、雀巢、阿华田、高乐高、益昌老街、旧街场、兰芳园",
        "sub_brands": "Meco、牛乳茶",
        "categories": "奶茶、果茶、巧克力粉、可可粉、抹茶粉、姜茶、柚子茶、酸梅汤",
        "flavors": "原味、草莓、麦香、巧克力、香芋、红豆、抹茶、柠檬",
        "processes": "速溶、即饮",
        "attributes": "冲泡、即食、热饮、冷饮、休闲、下午茶、杯装、袋装",
        "extra_attributes": "整箱、组合装、礼盒装、家庭装",
        "few_shots": """1. 「香飘飘原味奶茶80g*3杯即冲饮品」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "香飘飘", "子品牌/系列": "", "品类": "奶茶", "口味": "原味", "附加口味": "", 
       "加工工艺": "速溶", "功能特性": "即冲", "附加功能特性": "3杯装", "包装类型": "杯装", "包装数量": "3", "包装单位": "杯", 
       "规格": "80g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "休闲", "型号": ""
   }}

2. 「立顿柠檬红茶粉固体饮料1kg袋装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "立顿", "子品牌/系列": "", "品类": "红茶粉", "口味": "柠檬", "附加口味": "", 
       "加工工艺": "", "功能特性": "固体饮料", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "1kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "soybean_powder",
        "category_name": "豆粉",
        "brands": "维维、永和、龙王、冰泉、黑牛、九阳、北大荒、各种",
        "sub_brands": "",
        "categories": "豆奶粉、豆浆粉、黑豆粉、黄豆粉",
        "flavors": "原味、甜味、无糖、低糖、黑豆、红枣",
        "processes": "研磨、速溶、非转基因",
        "attributes": "早餐、营养、高蛋白、即冲、植物蛋白、无添加",
        "extra_attributes": "袋装、独立包装、大包装、家庭装",
        "few_shots": """1. 「维维维他型豆奶粉560g袋装早餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "维维", "子品牌/系列": "", "品类": "豆奶粉", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "维他型|早餐", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "560g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "早餐", "型号": ""
   }}

2. 「永和豆浆粉原味350g非转基因」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "永和", "子品牌/系列": "", "品类": "豆浆粉", "口味": "原味", "附加口味": "", 
       "加工工艺": "非转基因", "功能特性": "", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "350g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "packaged_instant_food",
        "category_name": "包装速食_自热食品",
        "brands": "海底捞、自嗨锅、莫小仙、开小灶、好欢螺、李子柒、螺霸王、白象、统一、康师傅",
        "sub_brands": "",
        "categories": "自热火锅、自热米饭、螺蛳粉、酸辣粉、南昌拌粉、热干面、方便面、速食粥、即食饭",
        "flavors": "麻辣、牛肉、番茄、酸辣、藤椒、菌菇、红烧、香辣",
        "processes": "自热、冻干、油炸、非油炸",
        "attributes": "即食、方便、夜宵、速食、免煮、冲泡",
        "extra_attributes": "盒装、袋装、桶装、整箱、组合装",
        "few_shots": """1. 「海底捞麻辣嫩牛自煮火锅套餐435g」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "海底捞", "子品牌/系列": "", "品类": "自热火锅", "口味": "麻辣嫩牛", "附加口味": "", 
       "加工工艺": "自热", "功能特性": "自煮", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "435g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "夜宵", "型号": ""
   }}

2. 「好欢螺螺蛳粉300g袋装加辣加臭」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "好欢螺", "子品牌/系列": "", "品类": "螺蛳粉", "口味": "加辣加臭", "附加口味": "", 
       "加工工艺": "", "功能特性": "速食", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "300g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "canned_meat",
        "category_name": "肉类罐头",
        "brands": "梅林、古龙、世棒、北戴河、德和、双汇、中粮",
        "sub_brands": "Spam",
        "categories": "午餐肉、红烧肉、猪肉罐头、牛肉罐头、火腿罐头、红烧排骨",
        "flavors": "原味、香辣、五香、玉米、蒜香",
        "processes": "高温杀菌、罐装",
        "attributes": "即食、方便、火锅、烹饪、应急、便携",
        "extra_attributes": "罐装、听装、整箱、组合装",
        "few_shots": """1. 「梅林午餐肉罐头340g火锅食材」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "梅林", "子品牌/系列": "", "品类": "午餐肉", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "火锅食材", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "340g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "火锅", "型号": ""
   }}

2. 「古龙红烧猪肉罐头227g即食」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "古龙", "子品牌/系列": "", "品类": "猪肉罐头", "口味": "红烧", "附加口味": "", 
       "加工工艺": "", "功能特性": "即食", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "227g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "canned_seafood",
        "category_name": "水产罐头",
        "brands": "鹰金钱、甘竹、古龙、林家铺子、金枪鱼、各种",
        "sub_brands": "",
        "categories": "鱼罐头、金枪鱼罐头、沙丁鱼罐头、鲮鱼罐头、带鱼罐头、黄花鱼罐头",
        "flavors": "豆豉、香辣、五香、油浸、水浸、茄汁、红烧",
        "processes": "高温杀菌、罐装",
        "attributes": "即食、下饭、烹饪、高蛋白、方便",
        "extra_attributes": "罐装、听装、整箱、组合装",
        "few_shots": """1. 「鹰金钱金奖豆豉鲮鱼罐头227g下饭菜」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "鹰金钱", "子品牌/系列": "", "品类": "鲮鱼罐头", "口味": "豆豉", "附加口味": "", 
       "加工工艺": "", "功能特性": "金奖|下饭菜", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "227g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "下饭", "型号": ""
   }}

2. 「雄鸡标油浸金枪鱼罐头185g沙拉」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雄鸡标", "子品牌/系列": "", "品类": "金枪鱼罐头", "口味": "油浸", "附加口味": "", 
       "加工工艺": "", "功能特性": "沙拉", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "185g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "沙拉", "型号": ""
   }}"""
    },
    {
        "file_suffix": "slippers",
        "category_name": "拖鞋",
        "brands": "回力、朴西、哈哇、各种、迪士尼、HelloKitty",
        "sub_brands": "",
        "categories": "拖鞋、凉拖、棉拖、人字拖、洞洞鞋、家居鞋",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "注塑",
        "attributes": "防滑、静音、踩屎感、厚底、EVA、PVC、亚麻、保暖、夏季、冬季、浴室、室内、室外、情侣、儿童",
        "extra_attributes": "一双、两双装、家庭装",
        "few_shots": """1. 「朴西浴室防滑拖鞋女夏季居家洗澡」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "朴西", "子品牌/系列": "", "品类": "拖鞋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "防滑|居家|洗澡", "附加功能特性": "夏季|女", "包装类型": "", "包装数量": "1", "包装单位": "双", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "浴室", "型号": ""
   }}

2. 「回力冬季棉拖鞋男士厚底保暖」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "回力", "子品牌/系列": "", "品类": "棉拖鞋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "厚底|保暖", "附加功能特性": "冬季|男士", "包装类型": "", "包装数量": "1", "包装单位": "双", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "冬季", "型号": ""
   }}"""
    },
    {
        "file_suffix": "wet_wipes",
        "category_name": "湿巾",
        "brands": "维达、心相印、清风、全棉时代、好奇、好孩子、babycare、得宝",
        "sub_brands": "",
        "categories": "湿巾、湿纸巾、消毒湿巾、婴儿湿巾、卸妆湿巾、厨房湿巾、厕纸湿巾",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "RO纯水",
        "attributes": "酒精、杀菌、抑菌、无酒精、无香、纯棉、加厚、手口专用、婴儿、成人、便携、独立包装、芦荟香、柠檬香",
        "extra_attributes": "包、桶装、盒装、整箱、组合装、大包装",
        "few_shots": """1. 「维达杀菌湿巾80片*3包家庭装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "维达", "子品牌/系列": "", "品类": "湿巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "杀菌", "附加功能特性": "家庭装", "包装类型": "包", "包装数量": "3", "包装单位": "包", 
       "规格": "80片", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "家庭", "型号": ""
   }}

2. 「全棉时代婴儿纯棉湿巾20片便携装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "全棉时代", "子品牌/系列": "", "品类": "婴儿湿巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "纯棉|便携", "附加功能特性": "", "包装类型": "包", "包装数量": "20", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "纯棉", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "sesame_paste",
        "category_name": "芝麻糊",
        "brands": "南方、智力、维维、五谷磨房、老金磨方、李子柒",
        "sub_brands": "",
        "categories": "芝麻糊、黑芝麻糊、芝麻粉、代餐糊",
        "flavors": "黑芝麻、红枣、核桃、原味、低糖、无糖",
        "processes": "研磨、熟制",
        "attributes": "即食、早餐、养生、乌发、代餐、无添加、高钙",
        "extra_attributes": "袋装、罐装、盒装、大包装",
        "few_shots": """1. 「南方黑芝麻糊600g袋装原味」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "南方", "子品牌/系列": "", "品类": "芝麻糊", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "早餐", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "600g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「老金磨方核桃芝麻黑豆粉500g罐装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "老金磨方", "子品牌/系列": "", "品类": "芝麻粉", "口味": "核桃|黑豆", "附加口味": "", 
       "加工工艺": "", "功能特性": "养生", "附加功能特性": "", "包装类型": "罐装", "包装数量": "", "包装单位": "", 
       "规格": "500g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "disposable_catering",
        "category_name": "餐饮一次性用品",
        "brands": "茶花、妙洁、克林莱、美丽雅、洁成、各种",
        "sub_brands": "",
        "categories": "纸杯、塑料杯、吸管、一次性碗、盘子、筷子、勺子、手套、桌布、打包盒",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "加厚、耐热、食品级、降解、环保、PE、PP、纸质、木质、竹质、一次性",
        "extra_attributes": "包、盒装、整箱、大包装、家用、商用",
        "few_shots": """1. 「加厚一次性纸杯50只装家用办公」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "纸杯", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "加厚|家用|办公", "附加功能特性": "", "包装类型": "袋装", "包装数量": "50", "包装单位": "只", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "纸", "产地": "", "等级": "", "场景": "办公", "型号": ""
   }}

2. 「美丽雅食品级一次性手套100只PE」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "美丽雅", "子品牌/系列": "", "品类": "一次性手套", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "食品级", "附加功能特性": "", "包装类型": "盒装", "包装数量": "100", "包装单位": "只", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "PE", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    }
]

DEFAULT_FIELD_DEFINITIONS = """   - **[包装单位]**：如袋、罐、盒、桶、包、瓶。
   - **[规格]**：净含量（100g、500g、250g、108g、160g、80g、200g等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：通常留空。
   - **[等级]**：通常留空。
   - **[场景]**：如休闲、办公室、家庭、聚会。
   - **[型号]**：通常留空。"""

TOWELS_FIELD_DEFINITIONS = """   - **[包装单位]**：如袋、罐、盒、桶、包、瓶。
   - **[规格]**：净含量/克重（如100g、120g、500g、12g、5L等）。
   - **[容量]**：通常留空（如1TB, 300mAh）。
   - **[尺寸]**：产品长宽尺寸（如34cm*76cm、70*140cm、160mmX200mm）。
   - **[颜色]**：产品颜色（如白色、蓝色、雅川青、粉色）。
   - **[材质]**：面料材质（如纯棉、全棉、竹纤维、纱布、不锈钢）。
   - **[产地]**：产地。
   - **[等级]**：产品等级（如一等品、优等品、A类、一级）。
   - **[场景]**：如家庭装、旅行装、餐饮装、酒店、洗脸、洗澡。
   - **[型号]**：如FS928。"""

for config in CONFIGS:
    field_defs = DEFAULT_FIELD_DEFINITIONS
    if config["file_suffix"] == "towels":
        field_defs = TOWELS_FIELD_DEFINITIONS

    content = TEMPLATE.replace("__CATEGORY_NAME__", config["category_name"]) \
                      .replace("__FILE_SUFFIX__", config["file_suffix"]) \
                      .replace("__BRANDS__", config["brands"]) \
                      .replace("__SUB_BRANDS__", config["sub_brands"]) \
                      .replace("__CATEGORIES__", config["categories"]) \
                      .replace("__FLAVORS__", config["flavors"]) \
                      .replace("__PROCESSES__", config["processes"]) \
                      .replace("__ATTRIBUTES__", config["attributes"]) \
                      .replace("__EXTRA_ATTRIBUTES__", config["extra_attributes"]) \
                      .replace("__FEW_SHOTS__", config["few_shots"]) \
                      .replace("__FIELD_DEFINITIONS__", field_defs)
    
    filename = f"ner_pipeline_{config['file_suffix']}.py"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Created {filename}")
