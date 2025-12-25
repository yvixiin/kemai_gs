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
        "file_suffix": "seafood_snacks",
        "category_name": "水产小食",
        "brands": "劲仔、良品铺子、三只松鼠、百草味、卫龙、口水娃、海欣、鱼泉、洞庭渔郡、老鲜生、海狸先生",
        "sub_brands": "深海小鱼、小鱼仔、海味、零食",
        "categories": "小鱼干、鱿鱼丝、鱼豆腐、蟹柳、海苔、鳗鱼丝、鱼排、鱼尾、鱼皮、虾干、海带结",
        "flavors": "香辣、麻辣、烧烤、原味、五香、酱汁、糖醋、山椒",
        "processes": "卤制、烤制、油炸、脱水、干制",
        "attributes": "即食、休闲、去头、去内脏、高蛋白、低脂",
        "extra_attributes": "整箱、家庭装、独立包装、小包装、散装、礼盒装",
        "few_shots": """1. 「劲仔深海小鱼干香辣味15g*20包整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "劲仔", "子品牌/系列": "深海小鱼", "品类": "小鱼干", "口味": "香辣味", "附加口味": "", 
       "加工工艺": "", "功能特性": "即食", "附加功能特性": "整箱", "包装类型": "袋装", "包装数量": "20", "包装单位": "包", 
       "规格": "15g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「百草味手撕鱿鱼条200g海鲜零食」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "百草味", "子品牌/系列": "", "品类": "鱿鱼条", "口味": "", "附加口味": "", 
       "加工工艺": "手撕", "功能特性": "海鲜零食", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "200g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "soap_handwash",
        "category_name": "香皂_洗手液",
        "brands": "舒肤佳、力士、多芬、六神、上海药皂、滴露、威露士、蓝月亮、狮王、花王、强生、纳爱斯",
        "sub_brands": "健康、除菌、滋润、清爽、泡沫",
        "categories": "香皂、洗手液、药皂、硫磺皂、洁肤皂、抑菌洗手液、泡沫洗手液、免洗洗手液",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "冷制、研磨",
        "attributes": "抑菌、杀菌、滋润、保湿、去油、除螨、清凉、护肤、温和、柠檬香、芦荟香、薰衣草香、花香、牛奶香、薄荷香、青柠香",
        "extra_attributes": "家庭装、促销装、组合装、补充装、泵头装",
        "few_shots": """1. 「舒肤佳柠檬清馨洗手液450ml抑菌」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "舒肤佳", "子品牌/系列": "", "品类": "洗手液", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "抑菌|柠檬清馨", "附加功能特性": "", "包装类型": "瓶装", "包装数量": "", "包装单位": "", 
       "规格": "450ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「六神艾叶除菌香皂125g*3块清凉」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "六神", "子品牌/系列": "", "品类": "香皂", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "除菌|艾叶", "附加功能特性": "清凉|3块装", "包装类型": "盒装", "包装数量": "3", "包装单位": "块", 
       "规格": "125g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "oatmeal",
        "category_name": "麦片",
        "brands": "桂格、西麦、王饱饱、好麦多、卡乐比、欧扎克、五谷磨房、雀巢、皇室、由于、阴山优麦",
        "sub_brands": "即食、快煮、奇亚籽、水果、坚果",
        "categories": "燕麦片、麦片、谷物麦片、纯燕麦、即食燕麦、煮食燕麦、复合麦片、燕麦麸皮",
        "flavors": "原味、水果、坚果、酸奶、牛奶、巧克力、红枣、草莓",
        "processes": "烘焙、压片、膨化",
        "attributes": "高膳食纤维、低脂、无糖、饱腹、代餐、早餐、即食、快煮",
        "extra_attributes": "袋装、罐装、大包装、家庭装、独立小包",
        "few_shots": """1. 「桂格即食燕麦片1000g袋装早餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "桂格", "子品牌/系列": "", "品类": "燕麦片", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "即食", "附加功能特性": "早餐", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "1000g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "早餐", "型号": ""
   }}

2. 「王饱饱酸奶果粒烘焙麦片400g代餐」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "王饱饱", "子品牌/系列": "", "品类": "麦片", "口味": "酸奶果粒", "附加口味": "", 
       "加工工艺": "烘焙", "功能特性": "代餐", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "400g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "adult_milk_powder",
        "category_name": "成人奶粉",
        "brands": "伊利、蒙牛、雀巢、安佳、德运、美可卓、飞鹤、完达山、光明、荷兰乳牛、秦俑",
        "sub_brands": "欣活、怡养、金装、中老年、学生",
        "categories": "成人奶粉、中老年奶粉、全脂奶粉、脱脂奶粉、高钙奶粉、学生奶粉、女士奶粉、羊奶粉、驼奶粉",
        "flavors": "原味、香草、蜂蜜",
        "processes": "喷雾干燥、配方",
        "attributes": "高钙、高铁、低脂、脱脂、无糖、富硒、多维、免疫、护骨、易吸收",
        "extra_attributes": "罐装、袋装、礼盒装、双罐装",
        "few_shots": """1. 「伊利欣活中老年奶粉900g听装高钙」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "伊利", "子品牌/系列": "欣活", "品类": "中老年奶粉", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "高钙", "附加功能特性": "", "包装类型": "听装", "包装数量": "", "包装单位": "", 
       "规格": "900g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「雀巢全脂奶粉1kg袋装学生成人」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "雀巢", "子品牌/系列": "", "品类": "全脂奶粉", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "学生|成人", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "1kg", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "womens_care",
        "category_name": "女士保养用品",
        "brands": "苏菲、护舒宝、高洁丝、七度空间、ABC、乐而雅、洁婷、自由点、倍舒特、怡丽",
        "sub_brands": "裸感、液体、考拉、极薄、安心裤",
        "categories": "卫生巾、护垫、安睡裤、卫生棉条、私处护理液",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "日用、夜用、超长、纯棉、网面、超薄、透气、抑菌、无感、防侧漏、量多、无香、花香、草本",
        "extra_attributes": "组合装、日夜组合、整箱、促销装、多包",
        "few_shots": """1. 「苏菲弹力贴身日用卫生巾230mm*10片」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "苏菲", "子品牌/系列": "弹力贴身", "品类": "卫生巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "日用", "附加功能特性": "", "包装类型": "", "包装数量": "10", "包装单位": "片", 
       "规格": "230mm", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「护舒宝液体卫生巾270mm*10片量多日用」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "护舒宝", "子品牌/系列": "液体", "品类": "卫生巾", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "量多|日用", "附加功能特性": "", "包装类型": "", "包装数量": "10", "包装单位": "片", 
       "规格": "270mm", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "porridge_jelly",
        "category_name": "粥饮_龟苓膏_凉粉",
        "brands": "银鹭、达利园、娃哈哈、亲亲、生和堂、王老吉、徐福记、喜之郎、同福",
        "sub_brands": "好粥道、精品",
        "categories": "八宝粥、黑米粥、绿豆汤、龟苓膏、凉粉、烧仙草、银耳汤、红豆汤、燕麦粥",
        "flavors": "原味、红豆、桂圆、莲子、蜂蜜、椰奶、木糖醇、紫薯",
        "processes": "熬制、即食",
        "attributes": "低糖、无糖、养生、代餐、早餐、清凉、解暑、去火",
        "extra_attributes": "整箱、礼盒装、组合装、碗装、杯装、罐装",
        "few_shots": """1. 「银鹭好粥道莲子玉米粥280g*12罐整箱」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "银鹭", "子品牌/系列": "好粥道", "品类": "八宝粥", "口味": "莲子玉米", "附加口味": "", 
       "加工工艺": "", "功能特性": "", "附加功能特性": "整箱", "包装类型": "罐装", "包装数量": "12", "包装单位": "罐", 
       "规格": "280g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「生和堂龟苓膏253g*3杯蜂蜜味」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "生和堂", "子品牌/系列": "", "品类": "龟苓膏", "口味": "蜂蜜味", "附加口味": "", 
       "加工工艺": "", "功能特性": "去火", "附加功能特性": "", "包装类型": "杯装", "包装数量": "3", "包装单位": "杯", 
       "规格": "253g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "sunflower_seeds",
        "category_name": "瓜子",
        "brands": "洽洽、老街口、童年记、华味亨、三胖蛋、良品铺子、三只松鼠、百草味、旭东、正林、大好大",
        "sub_brands": "皇葵、小黄袋",
        "categories": "葵花籽、西瓜子、南瓜子、白瓜子、吊瓜子、瓜子仁",
        "flavors": "原味、五香、焦糖、核桃、奶油、山核桃、海盐、绿茶、陈皮、红枣、藤椒",
        "processes": "炒制、煮制、烘烤",
        "attributes": "休闲、大颗粒、易剥、饱满、原香",
        "extra_attributes": "袋装、桶装、盒装、独立小包、称重",
        "few_shots": """1. 「洽洽香瓜子五香口味308g袋装」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "洽洽", "子品牌/系列": "", "品类": "葵花籽", "口味": "五香", "附加口味": "", 
       "加工工艺": "", "功能特性": "休闲", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "308g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「老街口山核桃味瓜子500g煮制」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "老街口", "子品牌/系列": "", "品类": "葵花籽", "口味": "山核桃味", "附加口味": "", 
       "加工工艺": "煮制", "功能特性": "", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "500g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "laundry_soap",
        "category_name": "洗衣皂",
        "brands": "立白、雕牌、超能、奇强、奥妙、汰渍、扇牌、固本、船牌、南极人",
        "sub_brands": "天然、植物、除菌、透明",
        "categories": "洗衣皂、内衣皂、透明皂、增白皂、婴儿皂、肥皂",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "去渍、增白、除菌、柔顺、护手、留香、天然、无磷、强力去污、温和、柠檬香、薰衣草香、椰油香、无香",
        "extra_attributes": "多块装、整箱、促销装、大块装",
        "few_shots": """1. 「立白透明洗衣皂202g*2块强力去渍」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "立白", "子品牌/系列": "", "品类": "透明皂", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "强力去渍", "附加功能特性": "2块装", "包装类型": "", "包装数量": "2", "包装单位": "块", 
       "规格": "202g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「超能植翠低泡洗衣皂126g*4内衣专用」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "超能", "子品牌/系列": "植翠", "品类": "洗衣皂", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "内衣专用", "附加功能特性": "4块装", "包装类型": "", "包装数量": "4", "包装单位": "块", 
       "规格": "126g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "facial_cleanser",
        "category_name": "洗面乳",
        "brands": "欧莱雅、妮维雅、曼秀雷敦、百雀羚、大宝、旁氏、多芬、芙丽芳丝、丝塔芙、自然堂、相宜本草",
        "sub_brands": "男士、水润、控油、氨基酸",
        "categories": "洗面奶、洁面乳、洁面膏、洁面泡、洁面慕斯",
        "flavors": "**此品类通常无口味，请保持为空，除非有极特殊情况**",
        "processes": "",
        "attributes": "控油、祛痘、保湿、美白、深层清洁、去黑头、补水、温和、氨基酸、去角质、收缩毛孔",
        "extra_attributes": "瓶装、管装、泵头装、促销装、套装",
        "few_shots": """1. 「欧莱雅男士火山岩控油洁面膏100ml」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "欧莱雅", "子品牌/系列": "男士", "品类": "洁面膏", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "控油", "附加功能特性": "火山岩", "包装类型": "管装", "包装数量": "", "包装单位": "", 
       "规格": "100ml", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「芙丽芳丝净润洗面霜100g氨基酸温和」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "芙丽芳丝", "子品牌/系列": "净润", "品类": "洗面霜", "口味": "", "附加口味": "", 
       "加工工艺": "", "功能特性": "氨基酸|温和", "附加功能特性": "", "包装类型": "管装", "包装数量": "", "包装单位": "", 
       "规格": "100g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "chilled_butter_cheese",
        "category_name": "冷藏奶油_奶酪_牛油",
        "brands": "安佳、总统、多美鲜、百吉福、妙可蓝多、伊利、蒙牛、光明、爱氏晨曦、乐芝牛、琪雷萨",
        "sub_brands": "金装、专业",
        "categories": "黄油、奶油、奶酪、芝士、淡奶油、稀奶油、奶酪棒、再制干酪、芝士片",
        "flavors": "原味、草莓、混合水果、巧克力",
        "processes": "发酵、再制",
        "attributes": "动物性、植物性、无盐、有盐、切片、马苏里拉、儿童、烘焙、涂抹、高钙",
        "extra_attributes": "块装、片装、条装、杯装",
        "few_shots": """1. 「安佳无盐黄油454g烘焙原料」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "安佳", "子品牌/系列": "", "品类": "黄油", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "无盐|烘焙", "附加功能特性": "", "包装类型": "块装", "包装数量": "", "包装单位": "", 
       "规格": "454g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "烘焙", "型号": ""
   }}

2. 「妙可蓝多奶酪棒500g混合水果味儿童」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "妙可蓝多", "子品牌/系列": "", "品类": "奶酪棒", "口味": "混合水果味", "附加口味": "", 
       "加工工艺": "", "功能特性": "儿童", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "500g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "stew_soup",
        "category_name": "炖_汤料",
        "brands": "家乐、王守义、安琪、豪吉、太太乐、海天、李锦记、百味斋、桥头、德庄",
        "sub_brands": "浓汤宝、十三香",
        "categories": "炖料、卤料、汤料、浓汤宝、鸡精、味精、高汤、炖肉料、火锅汤底",
        "flavors": "五香、麻辣、香辣、菌菇、老母鸡、猪骨、牛肉、三鲜",
        "processes": "浓缩、干燥",
        "attributes": "调味、炖肉、煲汤、卤制、提鲜、速溶",
        "extra_attributes": "盒装、袋装、块装、组合装",
        "few_shots": """1. 「家乐浓汤宝老母鸡汤32g*4块」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "家乐", "子品牌/系列": "浓汤宝", "品类": "汤料", "口味": "老母鸡汤", "附加口味": "", 
       "加工工艺": "浓缩", "功能特性": "煲汤", "附加功能特性": "4块装", "包装类型": "盒装", "包装数量": "4", "包装单位": "块", 
       "规格": "32g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「王守义炖肉料24g五香卤料」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "王守义", "子品牌/系列": "", "品类": "炖肉料", "口味": "五香", "附加口味": "", 
       "加工工艺": "", "功能特性": "炖肉|卤料", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "24g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}"""
    },
    {
        "file_suffix": "chocolate",
        "category_name": "巧克力",
        "brands": "德芙、费列罗、好时、士力架、健达、明治、歌帝梵、瑞特斯波德、每日黑巧、徐福记",
        "sub_brands": "丝滑、奇趣蛋、缤纷",
        "categories": "巧克力、黑巧克力、白巧克力、牛奶巧克力、夹心巧克力、松露巧克力、生巧、酒心巧克力",
        "flavors": "原味、榛子、杏仁、抹茶、草莓、朗姆酒、海盐、薄荷",
        "processes": "烘焙、手工",
        "attributes": "丝滑、浓郁、减糖、低脂、纯脂、代可可脂、休闲、送礼、情人节",
        "extra_attributes": "排块、盒装、礼盒装、散装、桶装",
        "few_shots": """1. 「德芙丝滑牛奶巧克力43g排块」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "德芙", "子品牌/系列": "丝滑", "品类": "牛奶巧克力", "口味": "原味", "附加口味": "", 
       "加工工艺": "", "功能特性": "丝滑", "附加功能特性": "", "包装类型": "排块", "包装数量": "", "包装单位": "", 
       "规格": "43g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
   }}

2. 「费列罗榛果威化巧克力30粒礼盒装送女友」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "费列罗", "子品牌/系列": "", "品类": "巧克力", "口味": "榛果", "附加口味": "", 
       "加工工艺": "", "功能特性": "送礼", "附加功能特性": "30粒", "包装类型": "礼盒装", "包装数量": "30", "包装单位": "粒", 
       "规格": "", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "送礼", "型号": ""
   }}"""
    },
    {
        "file_suffix": "peanuts",
        "category_name": "花生",
        "brands": "黄飞红、兴盛德、老街口、洽洽、百草味、三只松鼠、良品铺子、龙岩、酒鬼、春旺",
        "sub_brands": "麻辣花生、酒鬼花生",
        "categories": "花生、花生米、花生果、酒鬼花生、多味花生、鱼皮花生",
        "flavors": "原味、五香、麻辣、蒜香、盐焗、水煮、椒盐、蜂蜜、海苔",
        "processes": "油炸、烘烤、水煮、卤制",
        "attributes": "下酒、休闲、酥脆、去皮、带壳",
        "extra_attributes": "袋装、罐装、散装、真空装",
        "few_shots": """1. 「黄飞红麻辣花生210g下酒菜」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "黄飞红", "子品牌/系列": "", "品类": "花生", "口味": "麻辣", "附加口味": "", 
       "加工工艺": "", "功能特性": "下酒菜", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "210g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "下酒", "型号": ""
   }}

2. 「兴盛德蒜香花生米400g老字号」
   {{
       "id": "{barcode}",
       "企业": "", "品牌": "兴盛德", "子品牌/系列": "", "品类": "花生米", "口味": "蒜香", "附加口味": "", 
       "加工工艺": "", "功能特性": "老字号", "附加功能特性": "", "包装类型": "袋装", "包装数量": "", "包装单位": "", 
       "规格": "400g", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""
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
