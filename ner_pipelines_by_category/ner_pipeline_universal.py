import csv
import json
import os
import sys
import asyncio
import aiohttp
import time
from typing import Dict, List, Any

MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"
API_KEY = os.getenv("SILICONFLOW_API_KEY", "")
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"
CONCURRENCY = 15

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

def is_edible_category(name: str) -> bool:
    n = name.lower()
    edible_keys = [
        "奶粉", "奶", "果蔬汁", "饮料", "饮品", "食用", "蔬菜", "罐头", "瓜子", "花生", "核桃", "杏仁", "腰果", "开心果", "巴旦木",
        "蜜饯", "零食", "豆", "粥饮", "龟苓膏", "凉粉", "巧克力", "黄酒", "米酒", "滋补酒", "酒", "茶", "咖啡", "火锅", "炖", "汤料",
        "麦片", "纯奶", "加味奶", "酸奶", "乳酸菌", "水产", "冷藏", "冷冻", "半成品配料", "馅料", "肉类", "米", "面", "速食", "汤圆", "馄饨",
        "粽子", "蛋", "水果"
    ]
    return any(k in name for k in edible_keys) or any(k in n for k in ["milk", "yogurt", "juice", "drink", "food"]) 

def build_prompt_food(category_name: str, product_name: str, barcode: str) -> str:
    return (
        "你是一位商品数据治理专家，请对商品名称「{product_name}」（类别: {category_name}）进行NER，返回JSON：\n"
        "{\n"
        "\"子品牌/系列\":\"\",\"品类\":\"\",\"口味\":\"\",\"附加口味\":\"\",\"加工工艺\":\"\",\"功能特性\":\"\",\"附加功能特性\":\"\",\"包装类型\":\"\",\"包装数量\":\"\",\"包装单位\":\"\",\"规格\":\"\",\"容量\":\"\",\"尺寸\":\"\",\"颜色\":\"\",\"材质\":\"\",\"产地\":\"\",\"等级\":\"\",\"场景\":\"\",\"型号\":\"\"\n"
        "}\n\n"
        "字段说明：\n"
        "- 包装类型：如罐装、听装、袋装、盒装等\n"
        "- 包装数量：如*12、x6等（表示包装数量）\n"
        "- 包装单位：如桶、瓶、袋、罐等\n"
        "- 规格：如12g、50g、5L等（重量/体积）\n"
        "- 容量：如 1TB、300mAh等（存储/电池容量）\n"
        "- 尺寸：如160mm×200mm等\n"
        "- 颜色：如雅川青、黑色、白色等\n"
        "- 材质：如纯棉、不锈钢、塑料等\n"
        "- 等级：如一级、特级等\n"
        "- 场景：如家庭装、旅行装、餐饮装等\n"
        "- 型号：如FS928等\n\n"
        "补充规则（食品/饮料适用）：\n"
        "- 原文提取（宁缺毋滥）：所有字段取自原词，无则留空。\n"
        "- [口味]：包含‘风味’二字的词必须归入[口味]；‘浓香’‘清香’等亦可归入[口味]；次要风味归入[附加口味]。\n"
        "- [加工工艺]：压榨、浸出、古法、物理压榨、发酵、喷粉、干湿复合等。\n"
        "- [功能特性]/[附加功能特性]：如非转基因、有机、100%、等；附加特性以|分隔。\n"
        "- [等级]：一级、二级、三级、特级等必须填入[等级]。\n"
        "- [规格]/[容量]：食品的[容量]必须为空；体积/净含量填入[规格]。\n"
        "- 一词一用：同一关键词不可重复归类。\n"
        "- 完整性覆盖：尽量使提取字段还原名称主体。"
    )

def build_prompt_non_food(category_name: str, product_name: str, barcode: str) -> str:
    return (
        "你是一位商品数据治理专家，请对商品名称「{product_name}」（类别: {category_name}）进行NER，返回JSON：\n"
        "{\n"
        "\"子品牌/系列\":\"\",\"品类\":\"\",\"口味\":\"\",\"附加口味\":\"\",\"加工工艺\":\"\",\"功能特性\":\"\",\"附加功能特性\":\"\",\"包装类型\":\"\",\"包装数量\":\"\",\"包装单位\":\"\",\"规格\":\"\",\"容量\":\"\",\"尺寸\":\"\",\"颜色\":\"\",\"材质\":\"\",\"产地\":\"\",\"等级\":\"\",\"场景\":\"\",\"型号\":\"\"\n"
        "}\n\n"
        "字段说明：\n"
        "- 包装类型：如罐装、听装、袋装、盒装等\n"
        "- 包装数量：如*12、x6等（表示包装数量）\n"
        "- 包装单位：如桶、瓶、袋、罐等\n"
        "- 规格：如12g、50g、5L等（重量/体积）\n"
        "- 容量：如 1TB、300mAh等（存储/电池容量）\n"
        "- 尺寸：如160mm×200mm等\n"
        "- 颜色：如雅川青、黑色、白色等\n"
        "- 材质：如纯棉、不锈钢、塑料等\n"
        "- 等级：如一级、特级等\n"
        "- 场景：如家庭装、旅行装、餐饮装等\n"
        "- 型号：如FS928等\n\n"
        "补充规则（非食品/日用品适用）：\n"
        "- 原文提取：所有字段取自原词，无则留空。\n"
        "- [口味]与[附加口味]：必须为空。\n"
        "- [加工工艺]：如一次性、加厚、无痕、快干等。\n"
        "- [功能特性]/[附加功能特性]：以|分隔附加特性。\n"
        "- 一词一用：同一关键词不可重复归类。\n"
        "- 完整性覆盖：尽量使提取字段还原名称主体。"
    )

def build_prompt(category_name: str, product_name: str, barcode: str, edible: bool) -> str:
    if edible:
        return build_prompt_food(category_name, product_name, barcode).format(product_name=product_name, category_name=category_name)
    return build_prompt_non_food(category_name, product_name, barcode).format(product_name=product_name, category_name=category_name)

class ProgressMonitor:
    def __init__(self, total: int):
        self.total = total
        self.processed = 0
        self.start_time = time.time()
        self.lock = asyncio.Lock()
    async def update(self, count: int = 1):
        async with self.lock:
            self.processed += count
            elapsed = time.time() - self.start_time
            speed = self.processed / elapsed if elapsed > 0 else 0
            percent = (self.processed / self.total * 100) if self.total > 0 else 0
            remaining = ((self.total - self.processed) / speed) if speed > 0 else 0
            if self.processed % 5 == 0 or self.processed == self.total:
                print(f"[Progress] {percent:.1f}% ({self.processed}/{self.total}) | Time: {elapsed:.1f}s | Speed: {speed:.2f}it/s | ETA: {remaining:.1f}s")

def get_cache_key(item: Dict) -> str:
    b = str(item.get("barcode", "")).strip()
    n = str(item.get("product_name", "")).strip() or str(item.get("name", "")).strip()
    return f"{b}_{n}"

def load_cache(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {}
    return {}

def save_cache(path: str, cache: Dict[str, Any]):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

async def process_item(session: aiohttp.ClientSession, item: Dict, cache: Dict, monitor: ProgressMonitor, category_name: str, edible: bool) -> Dict:
    key = get_cache_key(item)
    if key in cache:
        await monitor.update()
        merged = {**item, **cache[key]}
        if not edible:
            merged[FIELD_MAP["口味"]] = ""
            merged[FIELD_MAP["附加口味"]] = ""
        return merged
    product_name = item.get("product_name", "") or item.get("name", "")
    barcode = item.get("barcode", "")
    if not product_name:
        await monitor.update()
        return item
    prompt = build_prompt(category_name, product_name, barcode, edible)
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"}
    }
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    retries = 0
    while retries < 3:
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    content = data["choices"][0]["message"]["content"]
                    try:
                        obj = json.loads(content)
                        processed = {}
                        for k, v in FIELD_MAP.items():
                            val = obj.get(k, "")
                            if isinstance(val, list):
                                val = "|".join(str(x) for x in val)
                            processed[v] = str(val).strip()
                        merged = {**item, **processed}
                        if not edible:
                            merged[FIELD_MAP["口味"]] = ""
                            merged[FIELD_MAP["附加口味"]] = ""
                        cache[key] = {**processed, FIELD_MAP["口味"]: merged[FIELD_MAP["口味"]], FIELD_MAP["附加口味"]: merged[FIELD_MAP["附加口味"]]}
                        await monitor.update()
                        return merged
                    except json.JSONDecodeError:
                        pass
                else:
                    pass
        except Exception:
            pass
        retries += 1
        await asyncio.sleep(1 * retries)
    await monitor.update()
    return item

async def process_batch(items: List[Dict], category_name: str, edible: bool) -> List[Dict]:
    cache_file = f"ner_cache_{category_name}.json"
    cache = load_cache(cache_file)
    monitor = ProgressMonitor(len(items))
    async with aiohttp.ClientSession() as session:
        sem = asyncio.Semaphore(CONCURRENCY)
        async def wrap(it):
            async with sem:
                return await process_item(session, it, cache, monitor, category_name, edible)
        tasks = [wrap(it) for it in items]
        results = await asyncio.gather(*tasks)
    save_cache(cache_file, cache)
    return results

def main():
    if not API_KEY:
        print("Missing SILICONFLOW_API_KEY in environment")
        return
    if len(sys.argv) < 3:
        print("Usage: python ner_pipeline_universal.py <input_csv> <output_csv> [cache_file]")
        return
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    cache_file = sys.argv[3] if len(sys.argv) > 3 else ""
    base = os.path.basename(input_file)
    category_name = os.path.splitext(base)[0]
    edible = is_edible_category(category_name)
    if not os.path.exists(input_file):
        print(f"Input not found: {input_file}")
        return
    with open(input_file, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        items = list(reader)
    if not items:
        print("No data rows. Exiting.")
        return
    loop = asyncio.get_event_loop()
    results = loop.run_until_complete(process_batch(items, category_name, edible))
    with open(output_file, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_HEADER)
        writer.writeheader()
        for item in results:
            row = {k: item.get(k, "") for k in OUTPUT_HEADER}
            writer.writerow(row)
    print(f"Saved to {output_file}")

if __name__ == "__main__":
    main()

