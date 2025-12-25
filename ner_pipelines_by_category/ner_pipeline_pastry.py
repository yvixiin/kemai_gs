#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
糕点/烘焙食品NER识别 - DeepSeek V3 优化版 (高并发单条模式)
模型: Pro/deepseek-ai/DeepSeek-V3 (SiliconFlow)
特性: 
1. 针对DeepSeek V3模型特性进行提示词优化
2. 采用单条高并发模式，提升处理速度
3. 针对糕点/面包/饼干类特性进行优化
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
INPUT_FILE = "../category_csv/糕点.csv"
OUTPUT_FILE = "ner_results_pastry.csv"
CACHE_FILE = "ner_cache_pastry.json"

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

# --- 优化后的提示词 (糕点/烘焙专用) ---
PROMPT_TEMPLATE = """你是一个商品数据治理专家。请对以下【糕点/烘焙食品】类商品标题进行NER识别，严格提取关键属性。

商品标题：{product_name}

核心规则（必须严格遵守）：
1. **原文提取（宁缺毋滥）**：
   - 所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。
   - 如果商品名称中没有对应信息，**必须留空**，**严禁编造**。

2. **属性归类与分离（优先填充主字段）**：
   - **[品牌]**：品牌名称。
     - **最高优先级**：必须优先识别品牌。若遇到未知或模糊的词，只要它们出现在品牌位置（通常是开头），**必须**归为[品牌]。**宁可错判为品牌，不可漏判导致品牌为空**。
     - 常见品牌：达利园、盼盼、好丽友、徐福记、稻香村、康师傅、统一、奥利奥、百草味、良品铺子、三只松鼠、桃李、曼可顿、宾堡、嘉士利、好吃点、旺旺、米老头、皇冠、丹麦蓝罐、桂发祥、津顺祥、众望、美焙辰、港荣、友臣、马大姐、金顺昌、德懋恭、御食园、东亮、莫小希、京都、金象康、秀峰、维之王、烘焙村、魔法士、豫竹、松洲园、丽林、智仁、月亮岛、兴穆、诗香味、月中桂、国祥、爱尚、蒲议、东旺、金御盛、现春、方锦记、心华、好巴食、金昇冠品、海玉、康福龙、赵州和盛、宗振、吴氏远久、乐锦记、曼悦芙、雅恩、南耀離、百利得、得力、味美欣、卡拉麦、豪灿、天飨、新欧乐、东阿、双沁、爱尚、北特、野风酥、丁丁发、菁毅、欧米尔、小步快跑、君子兰、古泉村、小饿小满足、馨小怡、诚和记、淘味熊、领鲜客、利仕爵、烘焙松鼠、吉麦芙、瑞丰兴业、鑫顺祥、妙可熊、伯力爵、金谷亭、小天鹅、三晟、亚可泰、桂花（若在开头且非口味描述）。
     - **品牌粘连处理**：
       - “达利园法式小面包” -> 品牌：“达利园”。
       - “好丽友Q蒂” -> 品牌：“好丽友”，子品牌：“Q蒂”。
       - “爱尚咪咪虾条” -> 品牌：“爱尚”，子品牌：“咪咪”。
       - “津顺祥老味道江米条” -> 品牌：“津顺祥”，子品牌：“老味道”。
       - “双沁一合酥” -> 品牌：“双沁”，子品牌：“一合酥”，品类：“酥”或“糕点”。
       - “桂花奶黄软心糕” -> 品牌：“桂花”，口味：“奶黄”，功能特性：“软心”，品类：“糕”或“糕点”。

   - **[子品牌/系列]**：产品系列名。
     - 常见系列：Q蒂、法式、软面包、派、蛋黄派、瑞士卷、小丸煎饼、脆司令、十八街、多菲角、麦风、3+2、太平、好吃点、雪饼、仙贝、小小酥、蒸蛋糕、魔方吐司、手撕面包、肉松饼、沙琪玛（若非品类通用名）、老味道、咪咪、一合酥、小浣熊、小当家、好劲道、脆丁壳、干脆面（若作为系列，通常是品类，但如“魔法士干脆面”中“干脆面”是品类，“魔法士”是品牌）、梅尼耶、小鱼糯糯、唱片面包、肥耳酥、猫耳朵、纯手工、每日坚果、老式、章鱼保罗。
     - **注意**：若“法式”、“欧式”等作为系列名的一部分（如“达利园法式小面包”），可提取“法式”作为系列或属性，视语境而定。通常“法式小面包”中，“法式”可归为[子品牌/系列]或[加工工艺]/[功能特性]，优先提取为[子品牌/系列]若其具有系列标识性。
     - **特殊示例**：“魔法士干脆面章鱼保罗海鲜味” -> 品牌：“魔法士”，子品牌/系列：“章鱼保罗”，品类：“干脆面”，口味：“海鲜味”。
     - “双沁一合酥” -> 品牌：“双沁”，子品牌：“一合酥”。注意：“一合酥”在此处为系列名。

   - **[品类]**：准确提取商品名称中的具体品类词。
     - **重要规则：品类必须是纯粹的名词，严禁包含修饰词（如口味、材质、工艺、功能特性）。**
     - **互斥性原则**：如果一个词（如“榴莲”）已经被识别为[口味]，它**绝不能**再出现在[品类]中。
     - **错误示例修正**：
       - “榴莲酥卷” -> 品类：“酥卷”，口味：“榴莲”。（**错误**：品类“榴莲酥卷”）
       - “蜂蜜蛋糕” -> 品类：“蛋糕”，口味：“蜂蜜”。（**错误**：品类“蜂蜜蛋糕”）
       - “全麦吐司面包” -> 品类：“吐司面包”或“吐司”，功能特性：“全麦”。（**错误**：品类“全麦吐司面包”）
       - “黑糖沙琪玛” -> 品类：“沙琪玛”，口味：“黑糖”。
       - “红枣核桃糕” -> 品类：“糕”或“糕点”，口味：“红枣”、“核桃”。
       - “岩烧乳酪吐司” -> 品类：“吐司”，口味：“乳酪”，加工工艺：“岩烧”。
     - 常见品类：面包、蛋糕、饼干、曲奇、威化、沙琪玛、麻花、月饼、桃酥、蛋卷、酥卷、华夫饼、吐司、三明治、汉堡、披萨、蛋黄酥、凤梨酥、绿豆糕、老婆饼、鲜花饼、青团、粽子、汤圆、八宝粥（若混入）、干脆面（若混入，如“魔法士干脆面”）、点心、糕点、酥饼、薄脆、苏打饼干、阿胶糕、腐乳（若混入，虽非糕点但需提取）。
     - **注意**：“干脆面”虽然属于方便面，但在休闲食品/糕点分类中也常见，应准确提取为“干脆面”。
     - “阿胶糕” -> 品类：“阿胶糕”。

   - **[口味]**：口感或风味描述。
     - 常见口味：巧克力、草莓、香蕉、牛奶、奶香、香橙、蓝莓、抹茶、红豆、绿豆、蛋黄、肉松、海苔、芝士、奶油、原味、葱香、香辣、牛肉、鸡汁、烧烤、柠檬、椰蓉、菠萝、紫薯、红枣、桂花、什锦。

   - **[加工工艺]**：“手工”、“纯手工”、“烘焙”、“蒸”、“手撕”、“岩烧”、“炭烧”、“发酵”、“起酥”、“涂层”、“手撕”。
   - **[认证/标准]**：认证/标准，如有机认证。
   - **[特性1]** / **[特性2]** / **[特性3]**：主要的产品特性。
     - 常见：“夹心”、、“爆浆”、全麦、粗粮、高纤维、代餐、早餐、休闲、老式、传统、手工、纯手工、短保、特产等（归为[特性]，“厚切”也可作[特性]）。
   - **[功能1]** / **[功能2]** / **[功能3]**：功能，如饱腹。
   - **[设计类型]**：设计类型。
   - **[套装/组合]**：
     - 常见：礼盒、礼包、组合装。
   - **[包装类型]**：包装形态描述。
     - 常见：袋、盒、箱、桶、罐、散装、迷你、独立包装。
     - 示例：“袋装” -> 包装类型：“袋”。
   - **[包装材质]**：如“铁盒”、“纸箱”。
   - **[包装数量]**：表示打包数量。**必须剔除非数字字符**。
     - 示例：“*12”、“*24”、“24枚” -> “24”。
     - “6包入” -> “6”。
   - **[包装单位]**：如袋、盒、箱、桶、枚、包。
   - **[规格]**：净含量（如105g, 120g）。
     - **重要**：只提取重量数值和单位，**必须剔除**包装单位（如“/袋”、“/盒”、“/桶”）和数量（如“*5”、“*24”、“24枚”）。
     - 示例：“400g/袋” -> “400g”。“360g*1” -> “360g”。“24枚666g” -> “666g”。
   - **[容量]**：通常留空。
   - **[尺寸]**：通常留空。
   - **[颜色]**：通常留空。
   - **[材质]**：通常留空。
   - **[产地]**：产地。
   - **[等级]**：通常留空。
   - **[纯度]**：通常留空。
   - **[适用人群/对象]**：如儿童、老人、孕妇。
   - **[场景]**：如早餐、下午茶、送礼。
   - **[型号]**：通常留空。

3. **一词一用（严禁重复）**：
   - 确保每个词只被分配到一个最合适的字段。


5. **完整性覆盖（防丢失）**：
   - 理想情况下，所有提取的字段值拼接起来（加上必要的连接词）应能还原商品名称的主体部分。
   - 请自我检查：**提取后剩余的词是否包含重要信息？**如果有，请重新分配到合适的字段。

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
def post_process_pastry(result, product_name):
    # 1. 包装数量清洗
    pack_qty = result.get("包装数量", "")
    if pack_qty:
        # 去除 "枚", "包", "袋" 等非数字字符，只保留数字
        # 注意：有时候包装数量可能是 "24枚" 这种格式
        digits = re.findall(r'\d+', str(pack_qty))
        if digits:
            result["包装数量"] = digits[-1]
        else:
            result["包装数量"] = "" 

    # 2. 包装类型推断
    pack_type = result.get("包装类型", "")
    if not pack_type:
        if "袋" in product_name:
            result["包装类型"] = "袋"
        elif "盒" in product_name:
            result["包装类型"] = "盒"
        elif "桶" in product_name:
            result["包装类型"] = "桶"
        elif "罐" in product_name:
            result["包装类型"] = "罐"
        elif "散装" in product_name:
            result["包装类型"] = "散装"
        elif "礼盒" in product_name:
            result["包装类型"] = "礼盒"

    # 3. 规格清洗 (强制剔除 /袋, /盒, *5 等)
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
            clean_spec = re.sub(r'[/\\][^\d]+', '', clean_spec) # 去除 /袋, /盒
            clean_spec = re.sub(r'\d+枚', '', clean_spec) # 去除 24枚
            result["规格"] = clean_spec.strip()
    
    # 4. 品类修正
    category = result.get("品类", "")
    if not category:
        if "面包" in product_name:
            result["品类"] = "面包"
        elif "蛋糕" in product_name:
            result["品类"] = "蛋糕"
        elif "饼干" in product_name:
            result["品类"] = "饼干"
        elif "麻花" in product_name:
            result["品类"] = "麻花"
        elif "沙琪玛" in product_name:
            result["品类"] = "沙琪玛"
    
    # 5. 特殊非糕点类修正
    if "腐乳" in product_name:
        # 腐乳不属于糕点，但若在列表中，尽可能归类或标记
        # 这里暂时不处理，或者可以将品类设为"腐乳"
        pass

    # 6. 品类净化 (移除已提取的口味/属性 + 强制移除常见修饰词)
    flavor = result.get("口味1", "")
    attribute = result.get("特性1", "")
    category = result.get("品类", "")
    
    if category:
        # 1. 移除已提取的字段
        if flavor and flavor in category and len(category) > len(flavor):
            category = category.replace(flavor, "").strip()
        if attribute and attribute in category and len(category) > len(attribute):
            category = category.replace(attribute, "").strip()
            
        # 2. 强制移除常见修饰词并回填 (防止模型漏提属性导致品类不纯，且防止信息丢失)
        modifier_map = {
            "全麦": "特性1", "高纤维": "特性1", "无糖": "特性1", "低糖": "特性1",
            "手撕": "加工工艺", "岩烧": "加工工艺", "纯手工": "加工工艺", "老式": "特性1", "传统": "特性1",
            "蜂蜜": "口味1", "黑糖": "口味1", "红糖": "口味1", "榴莲": "口味1", "草莓": "口味1", 
            "巧克力": "口味1", "芝士": "口味1", "奶油": "口味1", "奶黄": "口味1", 
            "肉松": "口味1", "海苔": "口味1", "抹茶": "口味1", "蓝莓": "口味1", 
            "蔓越莓": "口味1", "椰蓉": "口味1", "紫薯": "口味1"
        }
        
        for mod, field_name in modifier_map.items():
            if mod in category and len(category) > len(mod):
                category = category.replace(mod, "").strip()
                # 回填到对应字段
                current_val = result.get(field_name, "")
                if mod not in current_val:
                    if current_val:
                        # 如果已有值，不再追加，避免混乱，或者可以追加到特性2/3?
                        # 简单起见，追加到原字段
                        result[field_name] = current_val + "、" + mod
                    else:
                        result[field_name] = mod
        
        result["品类"] = category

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
                            
                            if post_process_pastry:
                                result = post_process_pastry(result, product_name)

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
