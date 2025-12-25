$categories = @(
    "伞",
    "儿童保养用品",
    "计生用品",
    "塑料杯_壶",
    "饰品",
    "筷_勺_刀_叉",
    "厨房纸巾",
    "奶瓶奶嘴",
    "男士内裤",
    "衣架",
    "口腔附属用品",
    "胶水_胶带",
    "男士保养用品",
    "餐桌用品",
    "办公用纸",
    "烹调器具",
    "浴室_淋浴配件",
    "女孩玩具",
    "装饰_摆件",
    "棋牌类",
    "陶瓷餐具",
    "婴儿拉拉裤",
    "被子",
    "化妆用品",
    "医护用品",
    "蒸锅_蒸笼",
    "电磁炉_电饼铛",
    "水桶_脸盆",
    "餐桌一次性用品",
    "厨房刀具",
    "喂哺辅助品",
    "压力锅",
    "手机及配件",
    "烹调一次性用品",
    "办公配件",
    "厨房砧板",
    "绘画_美术用品",
    "玻璃杯_壶",
    "厨房整理及设备",
    "酒具",
    "卡片类",
    "婴儿洗涤用品",
    "雨衣",
    "毛绒玩具",
    "男士服饰",
    "鞋配件",
    "不锈钢餐具",
    "音乐玩具",
    "保鲜_密封容器",
    "球类运动",
    "文胸",
    "其他一次性用品",
    "微波炉_家用电烤箱",
    "本册_便签",
    "女士袜",
    "家居植物",
    "家居电器",
    "洗衣_晒衣用品",
    "煎锅_煎盘",
    "帽子",
    "手工工具",
    "产妇服饰",
    "手套",
    "垃圾桶",
    "腰带",
    "保温杯",
    "奶锅",
    "女士内裤",
    "资料收纳品",
    "卫生间配件",
    "男士袜",
    "布鞋_棉鞋",
    "机油",
    "孕妇待产_护理用品",
    "锁扣_锁匙扣",
    "旅行_野营装备",
    "保暖商品",
    "休闲_生活用包"
)

$env:SILICONFLOW_API_KEY='sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot'

foreach ($cat in $categories) {
    # 尝试多种可能的后缀
    $possibleFiles = @(
        "c:\Users\Administrator\Desktop\kemai\category_csv\$cat.csv",
        "c:\Users\Administrator\Desktop\kemai\category_csv\${cat}类.csv"
    )
    
    $inputFile = ""
    foreach ($f in $possibleFiles) {
        if (Test-Path $f) {
            $inputFile = $f
            break
        }
    }
    
    # 特殊名称映射处理（如斜杠替换为下划线后需找回原文件）
    if (-not $inputFile) {
        $origCat = $cat -replace "_", "/"
        $f = "c:\Users\Administrator\Desktop\kemai\category_csv\$origCat.csv"
        if (Test-Path $f) {
            $inputFile = $f
        }
    }

    if ($inputFile) {
        $outputFile = "ner_pipelines_by_category/ner_results_$cat.csv"
        $cacheFile = "ner_pipelines_by_category/ner_cache_$cat.json"
        
        Write-Host "Processing $cat ..." -ForegroundColor Green
        python ner_pipelines_by_category/ner_pipeline_general_non_food.py "$inputFile" "$outputFile" "$cacheFile"
    } else {
        Write-Host "Warning: Input file for $cat not found." -ForegroundColor Yellow
    }
}
