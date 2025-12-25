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
   - **[包装单位]**：如袋、罐、盒、桶、包、瓶。
   - **[规格]**：净含量（100g、500g、250g、108g、160g、80g、200g等）。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[等级]**：通常留空。
   - **[场景]**：如休闲、办公室、家庭、聚会。
   - **[型号]**：通常留空。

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
        "file_suffix": "educational_toys",
        "category_name": "教育类玩具",
        "brands": "乐高、费雪、木玩世家、弥鹿、巧虎、各种",
        "sub_brands": "",
        "categories": "积木、拼图、早教机、点读笔、益智玩具、绘本",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "益智、早教、启蒙、木质、塑料、电子、双语",
        "extra_attributes": "盒装、套装",
        "few_shots": """1. 「弥鹿大块拼图儿童益智进阶」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "弥鹿", "子品牌/系列": "", "品类": "拼图", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "益智|进阶", "附加功能特性": "大块", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "纸", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「费雪声光安抚海马毛绒玩具」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "费雪", "子品牌/系列": "", "品类": "毛绒玩具", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "声光|安抚", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "毛绒", "产地": "", "等级": "", "场景": "睡眠", "型号": "海马"
   }}"""
    },
    {
        "file_suffix": "packaged_aquatic",
        "category_name": "包装水产类",
        "brands": "各种、海欣、安井、国联",
        "sub_brands": "",
        "categories": "海带、紫菜、虾皮、干贝、鱿鱼干、咸鱼、海蜇",
        "flavors": "原味、咸味",
        "processes": "干制、腌制、盐渍",
        "attributes": "干货、即食、煲汤、烹饪、特级",
        "extra_attributes": "袋装、盒装、散装",
        "few_shots": """1. 「福建头水紫菜50g无沙免洗」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "紫菜", "口味": "原味", "附加口味": "", 
       "加工工艺": "干制", "功能特性": "头水|无沙|免洗", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "50g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "福建", "等级": "", "场景": "煲汤", "型号": ""
   }}

2. 「淡干虾皮250g补钙」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "虾皮", "口味": "原味", "附加口味": "", 
       "加工工艺": "淡干", "功能特性": "补钙", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "250g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "烹饪", "型号": ""
   }}"""
    },
    {
        "file_suffix": "cleaning_equipment",
        "category_name": "打扫用具",
        "brands": "美丽雅、妙洁、茶花、各种、宝家洁、佳帮手",
        "sub_brands": "",
        "categories": "扫把、拖把、簸箕、垃圾桶、玻璃擦、粘毛器",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "套装、免手洗、旋转、吸水、不沾发、伸缩、家用",
        "extra_attributes": "个装、套装",
        "few_shots": """1. 「美丽雅胶棉拖把免手洗对折式」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "美丽雅", "子品牌/系列": "", "品类": "拖把", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "免手洗|对折式", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "胶棉", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}

2. 「茶花扫把簸箕套装不沾发」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "茶花", "子品牌/系列": "", "品类": "扫把套装", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "不沾发", "附加功能特性": "", "包装类型": "套装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "塑料", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}"""
    },
    {
        "file_suffix": "pens",
        "category_name": "笔",
        "brands": "晨光、得力、真彩、百乐、三菱、斑马、爱好、各种",
        "sub_brands": "",
        "categories": "中性笔、圆珠笔、铅笔、记号笔、荧光笔、钢笔、水彩笔",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "0.5mm、0.38mm、黑色、红色、蓝色、按动、速干、顺滑、大容量、可擦",
        "extra_attributes": "支装、盒装、12支装",
        "few_shots": """1. 「晨光中性笔黑色0.5mm按动式」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "晨光", "子品牌/系列": "", "品类": "中性笔", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "按动式|速干", "附加功能特性": "黑色|0.5mm", "包装类型": "支装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "0.5mm", "颜色": "黑色", "材质": "", "产地": "", "等级": "", "场景": "办公", "型号": ""
   }}

2. 「得力2B铅笔12支装考试专用」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "得力", "子品牌/系列": "", "品类": "铅笔", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "考试专用", "附加功能特性": "2B", "包装类型": "盒装", "包装数量": "12", "包装单位": "支", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "黑色", "材质": "木质", "产地": "", "等级": "", "场景": "考试", "型号": "2B"
   }}"""
    },
    {
        "file_suffix": "makeup_tools",
        "category_name": "化妆_美容工具",
        "brands": "尔木萄、贝览得、名创优品、各种、美宝莲",
        "sub_brands": "",
        "categories": "化妆刷、粉扑、美妆蛋、睫毛夹、修眉刀、化妆棉、双眼皮贴",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "柔软、亲肤、便携、不吃粉、初学者、套装",
        "extra_attributes": "盒装、袋装、支装、组合装",
        "few_shots": """1. 「尔木萄美妆蛋3个装不吃粉」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "尔木萄", "子品牌/系列": "", "品类": "美妆蛋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "不吃粉", "附加功能特性": "3个装", "包装类型": "盒装", "包装数量": "3", "包装单位": "个", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "海绵", "产地": "", "等级": "", "场景": "化妆", "型号": ""
   }}

2. 「贝览得修眉刀3支装新手防刮」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "贝览得", "子品牌/系列": "", "品类": "修眉刀", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "新手|防刮", "附加功能特性": "3支装", "包装类型": "袋装", "包装数量": "3", "包装单位": "支", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "不锈钢", "产地": "", "等级": "", "场景": "修眉", "型号": ""
   }}"""
    },
    {
        "file_suffix": "electric_kettle",
        "category_name": "电热水瓶_电热水壶",
        "brands": "美的、苏泊尔、九阳、小米、奥克斯、小熊、象印",
        "sub_brands": "",
        "categories": "电热水壶、电热水瓶、养生壶、烧水壶、恒温壶",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "304不锈钢、防烫、自动断电、大容量、恒温、快速烧水、智能、玻璃",
        "extra_attributes": "盒装",
        "few_shots": """1. 「美的电热水壶1.5L双层防烫304不锈钢」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "美的", "子品牌/系列": "", "品类": "电热水壶", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "双层防烫|304不锈钢", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "1.5L", "容量": "1.5L", "尺寸": "", "颜色": "", "材质": "304不锈钢", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}

2. 「苏泊尔养生壶1.8L多功能玻璃」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "苏泊尔", "子品牌/系列": "", "品类": "养生壶", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "多功能", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "1.8L", "容量": "1.8L", "尺寸": "", "颜色": "", "材质": "玻璃", "产地": "", "等级": "", "场景": "办公室", "型号": ""
   }}"""
    },
    {
        "file_suffix": "tea",
        "category_name": "茶",
        "brands": "大益、中茶、八马、天福茗茶、立顿、吴裕泰、张一元、各种",
        "sub_brands": "",
        "categories": "绿茶、红茶、乌龙茶、普洱茶、白茶、花茶、茉莉花茶、铁观音、龙井、大红袍",
        "flavors": "清香、浓香、醇厚、甘甜、陈香、花香",
        "processes": "炒青、发酵、陈化、紧压",
        "attributes": "特级、一级、明前、雨前、礼盒、有机、高山",
        "extra_attributes": "罐装、盒装、袋装、饼、砖",
        "few_shots": """1. 「西湖龙井明前特级250g礼盒装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "龙井", "口味": "清香", "附加口味": "", 
       "加工工艺": "炒青", "功能特性": "明前|特级", "附加功能特性": "礼盒装", "包装类型": "礼盒装", "包装数量": "", "包装单位": "", 
       "规格": "250g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "杭州", "等级": "特级", "场景": "送礼", "型号": ""
   }}

2. 「大益普洱茶7572熟茶357g饼茶」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "大益", "子品牌/系列": "7572", "品类": "普洱茶", "口味": "醇厚", "附加口味": "", 
       "加工工艺": "发酵", "功能特性": "熟茶", "附加功能特性": "饼茶", "包装类型": "纸包", "包装数量": "", "包装单位": "", 
       "规格": "357g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "云南", "等级": "", "场景": "", "型号": "7572"
   }}"""
    },
    {
        "file_suffix": "garbage_bags",
        "category_name": "垃圾袋",
        "brands": "美丽雅、妙洁、茶花、克林莱、洁成、各种",
        "sub_brands": "",
        "categories": "垃圾袋、背心袋、平口袋、抽绳袋",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "加厚、承重强、不漏水、手提、自动收口、黑色、彩色、大号、中号",
        "extra_attributes": "卷装、盒装、组合装",
        "few_shots": """1. 「美丽雅加厚垃圾袋黑色45*50cm」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "美丽雅", "子品牌/系列": "", "品类": "垃圾袋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "加厚|承重强", "附加功能特性": "黑色", "包装类型": "卷装", "包装数量": "", "包装单位": "", 
       "规格": "45*50cm", "容量": "", "尺寸": "45*50cm", "颜色": "黑色", "材质": "PE", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}

2. 「妙洁抽绳垃圾袋自动收口大号」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "妙洁", "子品牌/系列": "", "品类": "垃圾袋", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "抽绳|自动收口", "附加功能特性": "大号", "包装类型": "卷装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "大号", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "厨房", "型号": ""
   }}"""
    },
    {
        "file_suffix": "cigarette_accessories",
        "category_name": "香烟配套商品",
        "brands": "Zippo、佐罗、各种",
        "sub_brands": "",
        "categories": "打火机、烟灰缸、烟嘴、火石、煤油",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "防风、充气、一次性、金属、玻璃、过滤",
        "extra_attributes": "个装、盒装",
        "few_shots": """1. 「Zippo防风打火机经典黑裂漆」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "Zippo", "子品牌/系列": "", "品类": "打火机", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "防风|经典", "附加功能特性": "黑裂漆", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "黑色", "材质": "金属", "产地": "美国", "等级": "", "场景": "", "型号": ""
   }}

2. 「一次性打火机防风50只整盒」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "打火机", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "一次性|防风", "附加功能特性": "整盒", "包装类型": "盒装", "包装数量": "50", "包装单位": "只", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "塑料", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "bean_side_dishes",
        "category_name": "豆制品小菜",
        "brands": "祖名、各种、好巴食、金磨坊",
        "sub_brands": "",
        "categories": "豆腐干、腐竹、豆皮、素肉、豆干、千张",
        "flavors": "五香、麻辣、香辣、烧烤、原味",
        "processes": "卤制、烟熏、烘烤",
        "attributes": "即食、下饭、休闲、高蛋白、非油炸",
        "extra_attributes": "袋装、散装、真空装",
        "few_shots": """1. 「祖名五香豆腐干200g即食零食」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "祖名", "子品牌/系列": "", "品类": "豆腐干", "口味": "五香", "附加口味": "", 
       "加工工艺": "卤制", "功能特性": "即食", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "休闲", "型号": ""
   }}

2. 「好巴食麻辣豆干100g非油炸」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "好巴食", "子品牌/系列": "", "品类": "豆干", "口味": "麻辣", "附加口味": "", 
       "加工工艺": "", "功能特性": "非油炸", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "100g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "休闲", "型号": ""
   }}"""
    },
    {
        "file_suffix": "wok",
        "category_name": "炒锅",
        "brands": "苏泊尔、爱仕达、炊大皇、九阳、美的、双立人、康巴赫",
        "sub_brands": "火红点、不锈铁",
        "categories": "炒锅、平底锅、铁锅、不粘锅、麦饭石锅",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "铸造、涂层",
        "attributes": "不粘、无油烟、生铁、熟铁、304不锈钢、32cm、30cm、带盖、电磁炉通用",
        "extra_attributes": "盒装",
        "few_shots": """1. 「苏泊尔火红点不粘炒锅32cm无油烟」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "苏泊尔", "子品牌/系列": "火红点", "品类": "炒锅", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "不粘|无油烟", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "32cm", "容量": "", "尺寸": "32cm", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "厨房", "型号": ""
   }}

2. 「爱仕达铸铁炒锅30cm无涂层」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "爱仕达", "子品牌/系列": "", "品类": "炒锅", "口味": "", "附加口味": "", 
       "加工工艺": "铸铁", "功能特性": "无涂层", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "30cm", "容量": "", "尺寸": "30cm", "颜色": "", "材质": "铸铁", "产地": "", "等级": "", "场景": "厨房", "型号": ""
   }}"""
    },
    {
        "file_suffix": "baby_diapers",
        "category_name": "婴儿纸尿片_裤",
        "brands": "帮宝适、好奇、花王、大王、尤妮佳、安儿乐、雀氏、巴布豆、露安适",
        "sub_brands": "一级帮、麒麟、天使、光羽",
        "categories": "纸尿裤、拉拉裤、尿片、成长裤",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "超薄、透气、吸水、干爽、柔软、防侧漏、夜用、日用、NB、S、M、L、XL、XXL",
        "extra_attributes": "包、箱装、试用装、量贩装",
        "few_shots": """1. 「好奇麒麟裤L码40片超薄透气」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "好奇", "子品牌/系列": "麒麟", "品类": "拉拉裤", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "超薄|透气", "附加功能特性": "L码", "包装类型": "包", "包装数量": "40", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "L", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「花王妙而舒纸尿裤NB90片新生儿」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "花王", "子品牌/系列": "妙而舒", "品类": "纸尿裤", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "新生儿", "附加功能特性": "NB码", "包装类型": "包", "包装数量": "90", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "NB", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "domestic_wine",
        "category_name": "国产葡萄酒",
        "brands": "张裕、长城、王朝、威龙、通化、莫高",
        "sub_brands": "解百纳、干红、干白",
        "categories": "红葡萄酒、白葡萄酒、起泡酒、冰酒",
        "flavors": "干型、半干、半甜、甜型、果香、橡木香",
        "processes": "酿造、陈酿、橡木桶",
        "attributes": "解百纳、赤霞珠、蛇龙珠、梅洛、雷司令、年份、陈酿",
        "extra_attributes": "瓶装、礼盒装、双支装、整箱",
        "few_shots": """1. 「张裕解百纳干红葡萄酒750ml特选级」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "张裕", "子品牌/系列": "解百纳", "品类": "红葡萄酒", "口味": "干型", "附加口味": "", 
       "加工工艺": "陈酿", "功能特性": "特选级", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "750ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "烟台", "等级": "特选级", "场景": "佐餐", "型号": ""
   }}

2. 「长城五星赤霞珠干红葡萄酒750ml礼盒」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "长城", "子品牌/系列": "五星", "品类": "红葡萄酒", "口味": "干型", "附加口味": "", 
       "加工工艺": "", "功能特性": "赤霞珠", "附加功能特性": "礼盒装", "包装类型": "礼盒装", "包装数量": "", "包装单位": "", 
       "规格": "750ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "五星", "场景": "送礼", "型号": ""
   }}"""
    },
    {
        "file_suffix": "shaving_supplies",
        "category_name": "剃须用品",
        "brands": "吉列、飞利浦、博朗、舒适、阿帕齐、妮维雅、欧莱雅",
        "sub_brands": "锋速、致顺",
        "categories": "手动剃须刀、电动剃须刀、刀头、刀片、剃须泡、须后水",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "三层刀片、五层刀片、旋转式、往复式、充电、水洗、舒缓、薄荷、柠檬",
        "extra_attributes": "盒装、套装、支装、瓶装",
        "few_shots": """1. 「吉列锋速3手动剃须刀1刀架4刀头」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "吉列", "子品牌/系列": "锋速3", "品类": "手动剃须刀", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "3层刀片", "附加功能特性": "1刀架4刀头", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「妮维雅男士剃须泡200ml舒缓型」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "妮维雅", "子品牌/系列": "", "品类": "剃须泡", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "舒缓", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "200ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "electric_cooker",
        "category_name": "电饭煲_锅_电压力锅",
        "brands": "美的、苏泊尔、九阳、松下、小米、虎牌、象印",
        "sub_brands": "球釜、铁釜",
        "categories": "电饭煲、电压力锅、电火锅、电炖锅、空气炸锅",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "智能、预约、IH加热、不粘内胆、3L、4L、5L、多功能、高压",
        "extra_attributes": "盒装",
        "few_shots": """1. 「美的智能电饭煲4L大容量预约」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "美的", "子品牌/系列": "", "品类": "电饭煲", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "智能|预约", "附加功能特性": "大容量", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "4L", "容量": "4L", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}

2. 「苏泊尔球釜电压力锅5L双胆」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "苏泊尔", "子品牌/系列": "球釜", "品类": "电压力锅", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "双胆", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "5L", "容量": "5L", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "家用", "型号": ""
   }}"""
    },
    {
        "file_suffix": "hair_styling_coloring",
        "category_name": "整发_染发用品",
        "brands": "施华蔻、欧莱雅、花王、沙宣、杰士派、章华、温雅",
        "sub_brands": "斐丝丽、卓韵霜",
        "categories": "染发剂、发蜡、发泥、发胶、弹力素、啫喱水、定型喷雾",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "持久、定型、蓬松、遮白发、植物、无氨、泡沫、黑色、棕色、亚麻色",
        "extra_attributes": "盒装、瓶装",
        "few_shots": """1. 「施华蔻怡然染发霜3.0羊绒脂深棕」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "施华蔻", "子品牌/系列": "怡然", "品类": "染发霜", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "植物|无氨", "附加功能特性": "", "包装类型": "盒装", "包装数量": "", "包装单位": "", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "深棕", "材质": "", "产地": "", "等级": "", "场景": "", "型号": "3.0"
   }}

2. 「杰士派定型喷雾200ml加强定型」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "杰士派", "子品牌/系列": "", "品类": "定型喷雾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "加强定型", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "200ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "other_baby_paper",
        "category_name": "其他婴儿纸制品",
        "brands": "全棉时代、好孩子、babycare、好奇、各种",
        "sub_brands": "",
        "categories": "隔尿垫、一次性围兜、棉柔巾、婴儿纸巾、口水巾",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "防水、透气、一次性、纯棉、吸水、便携、加大",
        "extra_attributes": "包、盒装、袋装",
        "few_shots": """1. 「Babycare一次性隔尿垫20片L码」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "Babycare", "子品牌/系列": "", "品类": "隔尿垫", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "一次性|防水", "附加功能特性": "L码", "包装类型": "包", "包装数量": "20", "包装单位": "片", 
       "规格": "", "容量": "", "尺寸": "L", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "护理", "型号": ""
   }}

2. 「全棉时代婴儿纯棉柔巾100抽干湿两用」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "全棉时代", "子品牌/系列": "", "品类": "棉柔巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "干湿两用", "附加功能特性": "100抽", "包装类型": "盒装", "包装数量": "100", "包装单位": "抽", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "纯棉", "产地": "", "等级": "", "场景": "洗脸", "型号": ""
   }}"""
    },
    {
        "file_suffix": "chilled_meat_products",
        "category_name": "冷藏包装肉制品",
        "brands": "双汇、金锣、雨润、荷美尔、万威客、尊乐",
        "sub_brands": "王中王、椰果",
        "categories": "火腿肠、培根、香肠、烤肠、午餐肉、红肠、鸡胸肉",
        "flavors": "原味、玉米、香辣、黑胡椒、烟熏、蒜香",
        "processes": "低温、冷藏、烟熏、腌制",
        "attributes": "即食、低脂、高蛋白、无淀粉、早餐、烧烤",
        "extra_attributes": "袋装、盒装、真空装",
        "few_shots": """1. 「双汇王中王火腿肠270g*2袋」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "双汇", "子品牌/系列": "王中王", "品类": "火腿肠", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "即食", "附加功能特性": "", "包装类型": "袋装", "包装数量": "2", "包装单位": "袋", 
       "规格": "270g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "休闲", "型号": ""
   }}

2. 「荷美尔经典美式培根150g冷藏」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "荷美尔", "子品牌/系列": "", "品类": "培根", "口味": "原味", "附加口味": "", 
       "加工工艺": "烟熏", "功能特性": "美式|经典", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "150g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "早餐", "型号": ""
   }}"""
    },
    {
        "file_suffix": "packaged_vegetables_fungi",
        "category_name": "包装蔬菜_食用菌",
        "brands": "各种、北大荒、塞翁福",
        "sub_brands": "",
        "categories": "木耳、香菇、银耳、黄花菜、竹荪、干辣椒、花椒、八角",
        "flavors": "原味",
        "processes": "干制、脱水",
        "attributes": "干货、有机、特级、无根、压缩、调味",
        "extra_attributes": "袋装、盒装、散装",
        "few_shots": """1. 「北大荒黑木耳250g无根小碗耳」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "北大荒", "子品牌/系列": "", "品类": "木耳", "口味": "原味", "附加口味": "", 
       "加工工艺": "干制", "功能特性": "无根|小碗耳", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "250g", "容量": "", "尺寸": "", "颜色": "黑", "材质": "", "产地": "东北", "等级": "", "场景": "烹饪", "型号": ""
   }}

2. 「古田银耳200g糯耳即食」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "", "子品牌/系列": "", "品类": "银耳", "口味": "原味", "附加口味": "", 
       "加工工艺": "干制", "功能特性": "糯耳", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "白", "材质": "", "产地": "福建", "等级": "", "场景": "甜品", "型号": ""
   }}"""
    }
]

for config in CONFIGS:
    content = TEMPLATE.replace("__CATEGORY_NAME__", config["category_name"]) \
                      .replace("__FILE_SUFFIX__", config["file_suffix"]) \
                      .replace("__BRANDS__", config["brands"]) \
                      .replace("__SUB_BRANDS__", config["sub_brands"]) \
                      .replace("__CATEGORIES__", config["categories"]) \
                      .replace("__FLAVORS__", config["flavors"]) \
                      .replace("__PROCESSES__", config["processes"]) \
                      .replace("__ATTRIBUTES__", config["attributes"]) \
                      .replace("__EXTRA_ATTRIBUTES__", config["extra_attributes"]) \
                      .replace("__FEW_SHOTS__", config["few_shots"])
    
    filename = f"ner_pipeline_{config['file_suffix']}.py"
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Created {filename}")
