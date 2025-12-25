#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 采用单条高并发模式，提升处理速度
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
INPUT_FILE = "key_products_new_202511271016.csv"
OUTPUT_FILE = "ner_deepseek_v3_optimized_results.csv"
CACHE_FILE = "ner_cache_deepseek_v3.json"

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
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}
参考分类：{category_input}

核心规则（必须严格遵守）：
1. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - 如果商品名称中没有对应信息，**必须留空**，**严禁编造**。

2. **属性归类与分离（优先填充主字段）**：
   - **原则**：必须优先填充主字段（[口味]、[功能特性]）。只有当主字段已被占用，且还有其他同类描述时，才填入对应的[附加...]字段。
   - **[口味]**：主要的口味描述。
     - **强制规则**：凡是包含"风味"二字的词（如"四川风味"、"汉中风味"、"巴蜀风味"），**必须**归入[口味]列。
     - 如果没有"风味"词，则提取"浓香"、"清香"等作为[口味]。
   - **[附加口味]**：次要的口味描述。仅在[口味]已有值时使用。
     - 示例："四川风味原香菜籽油" -> [口味]="四川风味", [附加口味]="原香"。
   - **[加工工艺]**：明确的工艺描述，如"压榨"、"浸出"、"古法"、"物理压榨"。
   - **[功能特性]**：主要的产品特性，如"非转基因"、"有机"、"100%"。
   - **[附加功能特性]**：次要的特性描述。仅在[功能特性]已有值时使用。
     - 示例："非转基因纯正大豆油" -> [功能特性]="非转基因", [附加功能特性]="纯正"。
   - **[等级]**：出现"一级"、"二级"、"三级"、"特级"等等级词时，**必须**放入[等级]字段。

3. **品牌与企业**：
   - **[品牌]**：品牌名称（如“海天”）。
   - **[企业]**：企业名称（如“海天味业”），通常出现在包装背面，但在标题中若出现厂商全名可提取。
   - **[子品牌/系列]**：产品系列名（如“油司令”）。

4. **包装与规格**：
   - **[包装类型]**：包装形态，如“罐装”、“听装”、“瓶装”。
   - **[包装数量]**：如“*12”、“x6”。
   - **[包装单位]**：如“桶”、“瓶”、“箱”。
   - **[规格]**：液体/食品体积（5L、500ml）**必须**填入[规格]。
   - **[容量]**：电子产品容量（如1TB, 300mAh）。**食用油/食品的[容量]字段必须为空**。
   - **[尺寸]**：尺寸，如“160mmX200mm”。
   - **[颜色]**：颜色，如“雅川青”。
   - **[材质]**：材质，如“纯棉”、“不锈钢”。

5. **一词一用（严禁重复）**：
   - 禁止同一关键词在多个字段重复出现。
   - 例如："5L"提取为[规格]后，严禁再出现在[容量]或[型号]中。
   - 确保每个词只被分配到一个最合适的字段。

6. **完整性覆盖（防丢失）**：
   - 理想情况下，所有提取的字段值拼接起来（加上必要的连接词）应能还原商品名称的主体部分。
   - 请自我检查：**提取后剩余的词是否包含重要信息？**如果有，请重新分配到合适的字段。

参考示例：
1. 「海天油司令特香花生油4.9L」
{{"企业": "", "品牌": "海天", "子品牌/系列": "油司令", "品类": "花生油", "口味": "特香", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "4.9L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

2. 「绿宝大豆油5L」
{{"企业": "", "品牌": "绿宝", "子品牌/系列": "", "品类": "大豆油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

3. 「红蜻蜓一级物理压榨菜籽油5L」
{{"企业": "", "品牌": "红蜻蜓", "子品牌/系列": "", "品类": "菜籽油", "口味": "", "附加口味": "", "加工工艺": "物理压榨", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "一级", "场景": "", "型号": ""}}

4. 「西瑞汉中风味压榨原香菜籽油5L」
{{"企业": "", "品牌": "西瑞", "子品牌/系列": "", "品类": "菜籽油", "口味": "汉中风味", "附加口味": "原香", "加工工艺": "压榨", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

5. 「菜子王四川风味菜籽油5L」
{{"企业": "", "品牌": "菜子王", "子品牌/系列": "", "品类": "菜籽油", "口味": "四川风味", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

6. 「菜家村纯正菜籽油5L」
{{"企业": "", "品牌": "菜家村", "子品牌/系列": "", "品类": "菜籽油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "纯正", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

7. 「邦淇100%浓香菜籽油5L」
{{"企业": "", "品牌": "邦淇", "子品牌/系列": "", "品类": "菜籽油", "口味": "浓香", "附加口味": "", "加工工艺": "", "功能特性": "100%", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

8. 「多力黄金3益玉米油5L」
{{"企业": "", "品牌": "多力", "子品牌/系列": "黄金3益", "品类": "玉米油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装类型": "", "包装数量": "", "包装单位": "", "规格": "5L", "容量": "", "尺寸": "", "颜色": "", "材质": "", "产地": "", "等级": "", "场景": "", "型号": ""}}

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

OUTPUT_HEADER = ["barcode", "product_name", "category_input"] + list(FIELD_MAP.values())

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
        except Exception as e:
            print(f"[Warning] 读取缓存失败: {e}")
            return {}
    return {}

def save_cache(cache: Dict[str, Any]):
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Warning] 写入缓存失败: {e}")

# --- 核心逻辑 ---
# --- 后处理函数 ---
def post_process_result(result: Dict[str, Any], product_name: str) -> Dict[str, Any]:
    # 1. 等级清洗：如果等级词出现在属性中，移动到等级列
    grade_keywords = ["一级", "二级", "三级", "特级"]
    
    current_grade = result.get("等级", "")
    
    # 检查功能特性
    attr = result.get("功能特性", "")
    for kw in grade_keywords:
        if kw in attr:
            if not current_grade:
                result["等级"] = kw
            result["功能特性"] = attr.replace(kw, "").strip()
            
    # 检查附加功能特性
    extra_attr = result.get("附加功能特性", "")
    for kw in grade_keywords:
        if kw in extra_attr:
            if not current_grade:
                result["等级"] = kw
            result["附加功能特性"] = extra_attr.replace(kw, "").strip()

    # 2. 品牌补全：如果品牌为空，但子品牌不为空，且商品名以子品牌开头，则将子品牌升级为品牌
    brand = result.get("品牌", "")
    sub_brand = result.get("子品牌/系列", "")
    
    if not brand and sub_brand:
        # 简单的启发式规则：如果商品名以子品牌开头，说明它很可能是主品牌
        if product_name.startswith(sub_brand):
            result["品牌"] = sub_brand
            result["子品牌/系列"] = ""
            
    return result

async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict[str, Any], progress: ProgressMonitor, semaphore: asyncio.Semaphore):
    key = get_cache_key(item)
    if key in cache:
        await progress.update(1)
        return

    async with semaphore:
        product_name = item.get('product_name', item.get('name'))
        category_input = item.get('category', '')
        barcode = item['barcode']
        
        prompt = PROMPT_TEMPLATE.format(product_name=product_name, category_input=category_input, barcode=barcode)
        
        payload = {
            "model": MODEL_NAME,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "stream": False,
            "response_format": {"type": "json_object"},
            "include_reasoning": False
        }
        
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        }

        retries = 2
        for attempt in range(retries):
            try:
                async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()
                        content = data["choices"][0]["message"]["content"]
                        
                        # 解析结果
                        try:
                            clean_content = content.replace("```json", "").replace("```", "").strip()
                            result = json.loads(clean_content)
                            
                            # 验证ID是否匹配 (虽然单条处理不严格依赖ID，但验证一下更好)
                            res_id = str(result.get("id", result.get("ID", ""))).strip()
                            # if res_id and res_id != str(barcode):
                            #    print(f"[Warning] ID mismatch: {res_id} != {barcode}")

                            # 后处理
                            result = post_process_result(result, product_name)

                            # 存入缓存
                            cache[key] = result
                            break
                        except json.JSONDecodeError:
                            print(f"\n[Error] JSON解析失败 ({barcode}): {content[:50]}...")
                    elif response.status in [429, 503]:
                        wait_time = 1 + random.uniform(0, 1)
                        # print(f"[Retry] {response.status} for {barcode}, wait {wait_time:.1f}s")
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        print(f"\n[API Error] {response.status} - {await response.text()}")
            except Exception as e:
                # print(f"\n[Exception] {e}")
                if attempt < retries - 1:
                    await asyncio.sleep(1)
        
        await progress.update(1)

async def periodic_save_cache(cache: Dict[str, Any]):
    while True:
        await asyncio.sleep(5)
        save_cache(cache)

async def main():
    # 读取输入
    items = []
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            items = list(reader)
    except FileNotFoundError:
        print(f"错误: 找不到输入文件 {INPUT_FILE}")
        return

    print(f"共加载 {len(items)} 条数据")
    
    # 加载缓存
    cache = load_cache()
    progress = ProgressMonitor(len(items))
    
    # 限制并发
    semaphore = asyncio.Semaphore(CONCURRENCY)
    
    connector = aiohttp.TCPConnector(limit=CONCURRENCY)
    async with aiohttp.ClientSession(connector=connector) as session:
        print(f"开始处理 (并发: {CONCURRENCY})...")
        
        # 创建任务
        tasks = []
        for item in items:
            tasks.append(process_item(session, item, cache, progress, semaphore))
        
        # 启动定期保存缓存的任务 (可选，这里简单处理，最后保存)
        save_task = asyncio.create_task(periodic_save_cache(cache))
        
        # 等待所有任务完成
        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            print(f"\n[Fatal Error] Main loop crashed: {e}")
        finally:
            save_task.cancel()
    
    # 最终保存缓存
    save_cache(cache)

    # 写入结果
    print("\n写入结果文件...")
    with open(OUTPUT_FILE, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        
        for item in items:
            key = get_cache_key(item)
            res = cache.get(key, {})
            
            row = {
                "barcode": item['barcode'],
                "product_name": item.get('product_name', item.get('name')),
                "category_input": item.get('category', '')
            }
            
            # 填充NER结果
            for ch_key, en_key in FIELD_MAP.items():
                row[en_key] = res.get(ch_key, "")
            
            writer.writerow(row)
            
    print(f"完成! 结果已保存至 {OUTPUT_FILE}")

if __name__ == "__main__":
    # Windows下EventLoop策略
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
