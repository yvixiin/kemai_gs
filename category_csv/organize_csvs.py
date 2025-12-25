
import os
import shutil
import time

# The text provided by the user (Latest version)
classification_text = """
1. 三级分类：一次性用品 | 四级分类：其他一次性用品, 增香除味用品, 烧烤用品, 烹调一次性用品, 餐桌一次性用品, 餐饮一次性用品 
2. 三级分类：个人清洁用品 | 四级分类：整发/染发用品, 沐浴露, 洗发/护发品, 洗面乳, 香皂/洗手液 
3. 三级分类：五金/工具/电器配件 | 四级分类：便携式灯具, 建筑五金, 手工工具, 灯具, 灯泡/灯具配件, 电动工具, 电器配件, 电工胶带/涂料/墙纸, 电池 
4. 三级分类：产妇商品 | 四级分类：产妇图书音像, 产妇护肤用品, 产妇服饰, 产妇配饰, 产妇鞋帽袜 
5. 三级分类：体育用品 | 四级分类：休闲娱乐, 健身器材, 棋牌类, 水上运动, 滚轴溜冰/轮滑/滑板, 球类运动, 运动装备/保护用品, 钓鱼类 
6. 三级分类：保健食品 | 四级分类：传统滋补品, 保健品, 减肥食品, 无糖食品, 营养品 
7. 三级分类：保养美妆用品 | 四级分类：儿童保养用品, 化妆/美容工具, 化妆用品, 女士保养用品, 男士保养用品, 饰品 
8. 三级分类：保暖商品 | 四级分类：保暖商品 
9. 三级分类：内衣 | 四级分类：儿童内衣, 儿童内裤, 女士内衣, 女士内裤, 文胸, 男士内衣, 男士内裤, 睡衣 
10. 三级分类：冰品 | 四级分类：冰棒/棒冰, 冰淇淋, 食用冰 
11. 三级分类：冰鲜水产类 | 四级分类：无 
12. 三级分类：冲调食品 | 四级分类：其他冲调食品, 冲调食品礼盒, 核桃粉, 芝麻糊, 豆粉, 麦片 
13. 三级分类：冲调饮品 | 四级分类：休闲冲泡饮品, 冲调用糖, 咖啡, 茶 
14. 三级分类：冷冻食品 | 四级分类：冷冻休闲食品, 冷冻包装水产, 冷冻包装水果, 冷冻包装水饺, 冷冻包装汤圆, 冷冻包装米/面速食, 冷冻包装肉类, 冷冻包装蔬菜, 冷冻包装面点/米制品, 冷冻包装馄饨, 冷冻半成品配料/馅料, 冷冻火锅食品, 冷冻粽子 
15. 三级分类：冷藏冷冻乳制品 | 四级分类：冷冻奶油/奶酪, 冷藏奶油/奶酪/牛油, 冷藏酸奶, 冷藏鲜奶 
16. 三级分类：国产水果 | 四级分类：国产仁果类, 国产柑橘类, 国产核果类, 国产浆果类, 国产瓜果类, 带刺果类, 干果类, 水果礼盒, 精品水果 
17. 三级分类：国产肉类 | 四级分类：国产禽肉, 国产畜肉, 肉类礼盒 
18. 三级分类：国产蔬菜 | 四级分类：国产菌菇类, 国产根茎类, 国产叶菜类, 国产瓜果类, 国产花菜类, 国产水生类, 国产豆类, 国产葱蒜类, 蔬菜礼盒 
19. 三级分类：国际水果 | 四级分类：国际仁果类, 国际柑橘类, 国际核果类, 国际浆果类, 国际瓜果类, 国际热带水果, 国际坚果类, 水果礼盒, 精品水果 
20. 三级分类：国际肉类 | 四级分类：国际禽肉, 国际畜肉, 肉类礼盒 
21. 三级分类：国际蔬菜 | 四级分类：国际菌菇类, 国际根茎类, 国际叶菜类, 国际瓜果类, 国际花菜类, 国际水生类, 国际豆类, 国际葱蒜类, 蔬菜礼盒 
22. 三级分类：糕点 | 四级分类：蛋糕, 面包, 月饼, 饼干, 点心, 糕点礼盒 
23. 三级分类：干果 | 四级分类：其他干果, 干果礼盒, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木 
24. 三级分类：干货 | 四级分类：其他干货, 干货礼盒, 木耳, 香菇, 银耳, 海带, 紫菜, 粉丝, 粉条, 腐竹 
25. 三级分类：干果坚果 | 四级分类：其他干果坚果, 干果坚果礼盒, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木 
26. 三级分类：干果蜜饯 | 四级分类：其他干果蜜饯, 干果蜜饯礼盒, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木, 蜜饯类/蔬果脆 
27. 三级分类：干果零食 | 四级分类：其他干果零食, 干果零食礼盒, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木, 休闲素食, 水产小食, 肉类小食, 豆类 
28. 三级分类：干果礼盒 | 四级分类：干果礼盒, 坚果礼盒, 蜜饯礼盒, 零食礼盒 
29. 三级分类：干果蜜饯礼盒 | 四级分类：干果蜜饯礼盒, 坚果礼盒, 零食礼盒 
30. 三级分类：干果零食礼盒 | 四级分类：干果零食礼盒, 坚果礼盒, 蜜饯礼盒, 零食礼盒 
31. 三级分类：干果坚果礼盒 | 四级分类：干果坚果礼盒, 零食礼盒 
32. 三级分类：干果蜜饯零食礼盒 | 四级分类：干果蜜饯零食礼盒, 坚果礼盒, 零食礼盒 
33. 三级分类：干果坚果蜜饯礼盒 | 四级分类：干果坚果蜜饯礼盒, 零食礼盒 
34. 三级分类：干果坚果蜜饯零食礼盒 | 四级分类：干果坚果蜜饯零食礼盒, 零食礼盒 
35. 三级分类：干果类 | 四级分类：其他干果, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木 
36. 三级分类：蜜饯类 | 四级分类：其他蜜饯, 蜜饯类/蔬果脆 
37. 三级分类：零食类 | 四级分类：其他零食, 休闲素食, 水产小食, 肉类小食, 豆类 
38. 三级分类：干果蜜饯类 | 四级分类：其他干果蜜饯, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木, 蜜饯类/蔬果脆 
39. 三级分类：干果零食类 | 四级分类：其他干果零食, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木, 休闲素食, 水产小食, 肉类小食, 豆类 
40. 三级分类：蜜饯零食类 | 四级分类：其他蜜饯零食, 蜜饯类/蔬果脆, 休闲素食, 水产小食, 肉类小食, 豆类 
41. 三级分类：干果蜜饯零食类 | 四级分类：其他干果蜜饯零食, 瓜子, 花生, 核桃, 杏仁, 腰果, 开心果, 碧根果, 巴旦木, 蜜饯类/蔬果脆, 休闲素食, 水产小食, 肉类小食, 豆类 
42. 三级分类：坚果/蜜饯/零食 | 四级分类：休闲即食蛋类, 休闲素食, 核果, 水产小食, 瓜子, 肉类小食, 花生, 蜜饯类/蔬果脆, 豆类 
43. 三级分类：糖果/巧克力/果冻布丁 | 四级分类：巧克力, 果冻布丁, 糖果, 糖果礼盒 
44. 三级分类：饼干/糕点/膨化 | 四级分类：饼干, 糕点, 膨化食品, 饼干礼盒, 糕点礼盒, 膨化食品礼盒 
45. 三级分类：饮料 | 四级分类：碳酸饮料, 水, 茶饮料, 纯果蔬汁饮料, 浓缩果蔬汁饮料, 含乳饮料, 植物蛋白饮料, 功能饮料, 风味饮料, 咖啡饮料, 固体饮料, 饮料礼盒 
46. 三级分类：酒 | 四级分类：白酒, 啤酒, 葡萄酒, 黄酒, 米酒, 药酒, 洋酒, 保健酒, 酒礼盒 
47. 三级分类：香烟 | 四级分类：香烟 
48. 三级分类：食用油 | 四级分类：花生油, 大豆油, 菜籽油, 葵花籽油, 玉米油, 橄榄油, 调和油, 芝麻油, 核桃油, 亚麻籽油, 食用油礼盒 
49. 三级分类：粮食 | 四级分类：大米, 面粉, 杂粮, 粮食礼盒 
50. 三级分类：米面速食品 | 四级分类：方便面, 挂面, 米粉, 面条, 速冻米面, 米面速食礼盒 
51. 三级分类：罐头食品 | 四级分类：肉类罐头, 鱼类罐头, 水果罐头, 蔬菜罐头, 罐头食品礼盒 
52. 三级分类：调味品 | 四级分类：半成品配料, 火锅配料, 炖/汤料, 盐/调味糖, 调味油汁/料酒, 调味粉/干调味料, 调味酱油, 调味酱类, 调味醋 
53. 三级分类：酱料 | 四级分类：豆瓣酱, 辣椒酱, 番茄酱, 沙拉酱, 花生酱, 芝麻酱, 果酱, 酱料礼盒 
54. 三级分类：醋 | 四级分类：陈醋, 香醋, 米醋, 白醋, 醋礼盒 
55. 三级分类：酱油 | 四级分类：生抽, 老抽, 酱油礼盒 
56. 三级分类：盐 | 四级分类：食盐, 盐礼盒 
57. 三级分类：糖 | 四级分类：白砂糖, 冰糖, 红糖, 糖礼盒 
58. 三级分类：味精鸡精 | 四级分类：味精, 鸡精, 味精鸡精礼盒 
59. 三级分类：香料 | 四级分类：八角, 桂皮, 香叶, 花椒, 胡椒, 香料礼盒 
60. 三级分类：干货礼盒 | 四级分类：干货礼盒, 木耳礼盒, 香菇礼盒, 银耳礼盒, 海带礼盒, 紫菜礼盒, 粉丝礼盒, 粉条礼盒, 腐竹礼盒 
61. 三级分类：调味品礼盒 | 四级分类：调味品礼盒, 酱油礼盒, 醋礼盒, 盐礼盒, 糖礼盒, 味精鸡精礼盒, 香料礼盒 
62. 三级分类：米面油礼盒 | 四级分类：米面油礼盒, 大米礼盒, 面粉礼盒, 杂粮礼盒, 食用油礼盒 
63. 三级分类：休闲食品礼盒 | 四级分类：休闲食品礼盒, 糖果礼盒, 饼干礼盒, 糕点礼盒, 膨化食品礼盒, 干果礼盒, 坚果礼盒, 蜜饯礼盒, 零食礼盒 
64. 三级分类：生鲜礼盒 | 四级分类：生鲜礼盒, 水果礼盒, 蔬菜礼盒, 肉类礼盒, 水产礼盒 
65. 三级分类：熟食礼盒 | 四级分类：熟食礼盒, 肉类熟食礼盒, 禽类熟食礼盒, 水产熟食礼盒 
66. 三级分类：礼品礼盒 | 四级分类：礼品礼盒, 食品礼盒, 非食品礼盒 
67. 三级分类：食品礼盒 | 四级分类：食品礼盒, 休闲食品礼盒, 生鲜礼盒, 熟食礼盒, 米面油礼盒, 调味品礼盒, 干货礼盒 
68. 三级分类：非食品礼盒 | 四级分类：非食品礼盒, 日用品礼盒, 化妆品礼盒, 保健品礼盒, 体育用品礼盒 
69. 三级分类：日用品礼盒 | 四级分类：日用品礼盒, 清洁用品礼盒, 护理用品礼盒, 家居用品礼盒 
70. 三级分类：化妆品礼盒 | 四级分类：化妆品礼盒, 护肤品礼盒, 彩妆礼盒, 香水礼盒 
71. 三级分类：保健品礼盒 | 四级分类：保健品礼盒, 保健食品礼盒, 保健酒礼盒, 保健茶礼盒 
72. 三级分类：体育用品礼盒 | 四级分类：体育用品礼盒, 健身器材礼盒, 运动装备礼盒, 棋牌类礼盒 
73. 三级分类：小家电 | 四级分类：个人护理电器, 室内电暖器, 家居电器, 微波炉/家用电烤箱, 电炖锅/电蒸锅, 电热水瓶/电热水壶, 电磁炉/电饼铛, 电风扇, 电饭煲/锅/电压力锅, 通讯设备, 钟表/电子台历, 音响设备及配件, 食品料理/榨汁机, 饮水机/净水器 
74. 三级分类：家居器皿 | 四级分类：不锈钢杯, 保温壶, 保温杯, 咖啡具, 塑料杯/壶, 玻璃杯/壶, 茶具, 运动水壶, 酒具, 陶瓷马克杯 
75. 三级分类：炊具 | 四级分类：压力锅, 奶锅, 水壶, 汤锅, 火锅, 炒锅, 煎锅/煎盘, 煲类, 蒸锅/蒸笼, 锅具配件 
76. 三级分类：餐具及配件 | 四级分类：不锈钢餐具, 其他材质餐具, 塑胶/密胺餐具, 套装餐具, 微波专用餐具, 玻璃餐具, 筷/勺/刀/叉, 陶瓷餐具, 餐桌用品 
77. 三级分类：配饰 | 四级分类：丝巾/围巾/披肩, 口罩, 太阳镜, 帽子, 手套, 手饰/胸饰, 眼罩, 耳罩/耳暖, 腰带, 钱包, 锁扣/锁匙扣, 领带/领结 
78. 三级分类：加工蛋类 | 四级分类：无 
79. 三级分类：手工制作休闲品 | 四级分类：无 
80. 三级分类：水产干货 | 四级分类：无 
81. 三级分类：活鲜水产类 | 四级分类：无 
82. 三级分类：贝类 | 四级分类：无 
83. 三级分类：进口水产类 | 四级分类：无 
84. 三级分类：野营用品 | 四级分类：无 
85. 三级分类：儿童玩具 | 四级分类：益智玩具, 遥控玩具, 毛绒玩具, 模型玩具, 积木玩具, 电动玩具, 儿童玩具礼盒 
86. 三级分类：儿童服饰 | 四级分类：儿童上衣, 儿童裤子, 儿童裙子, 儿童外套, 儿童内衣, 儿童内裤, 儿童鞋帽袜, 儿童服饰礼盒 
87. 三级分类：儿童用品 | 四级分类：儿童玩具, 儿童服饰, 儿童护理用品, 儿童食品, 儿童用品礼盒 
88. 三级分类：宠物食品 | 四级分类：狗粮, 猫粮, 宠物零食, 宠物食品礼盒 
89. 三级分类：宠物用品 | 四级分类：宠物玩具, 宠物服饰, 宠物护理用品, 宠物用品礼盒 
90. 三级分类：宠物食品用品 | 四级分类：狗粮, 猫粮, 宠物零食, 宠物玩具, 宠物服饰, 宠物护理用品, 宠物食品礼盒, 宠物用品礼盒 
91. 三级分类：其他商品 | 四级分类：其他商品
"""

# Directory to process
target_dir = r"c:\Users\Administrator\Desktop\kemai\category_csv"

# Normalize function: replace / with _
def normalize(name):
    return name.replace('/', '_').replace('\\', '_')

# Parse the classification text
category_map = {}
for line in classification_text.strip().split('\n'):
    line = line.strip()
    if not line:
        continue
    
    parts = line.split('|')
    if len(parts) != 2:
        continue
        
    third_level_part = parts[0].strip()
    fourth_level_part = parts[1].strip()
    
    third_level_name = third_level_part.split('：')[1].strip()
    fourth_level_content = fourth_level_part.split('：')[1].strip()
    
    # Map Level 3 name to itself (handling files named after Level 3)
    category_map[third_level_name] = third_level_name
    category_map[normalize(third_level_name)] = third_level_name
    
    if fourth_level_content != '无':
        # Split by comma
        fourth_levels = fourth_level_content.split(',')
        for fl in fourth_levels:
            fl = fl.strip()
            if fl:
                category_map[fl] = third_level_name
                category_map[normalize(fl)] = third_level_name

# Get list of CSV files
csv_files = [f for f in os.listdir(target_dir) if f.endswith('.csv')]

# Plan moves
moves = []
unmatched = []
already_organized = 0

for filename in csv_files:
    name_no_ext = filename[:-4]
    
    # Check if already inside a subdirectory (os.listdir only gives top level if path is dir, 
    # but here we are listing target_dir. If files are already moved, they won't show up here unless they are in root)
    # The files listed are in root of target_dir.
    
    # Try match
    if name_no_ext in category_map:
        moves.append((filename, category_map[name_no_ext]))
    else:
        # Try normalized match if the map key wasn't normalized (though I normalized map keys too)
        # Check against normalized filename
        normalized_name = normalize(name_no_ext)
        if normalized_name in category_map:
            moves.append((filename, category_map[normalized_name]))
        else:
             unmatched.append(filename)

print(f"Total CSV files in root: {len(csv_files)}")
print(f"Matched for moving: {len(moves)}")
print(f"Unmatched: {len(unmatched)}")

if len(unmatched) > 0:
    print(f"\n--- Unmatched Files ({len(unmatched)}) ---")
    # Sort for easier reading
    unmatched.sort()
    for f in unmatched:
        print(f)

# Execute moves
if len(moves) > 0:
    print("\nExecuting moves...")
    success_count = 0
    error_count = 0
    
    for filename, dest_folder in moves:
        folder_path = os.path.join(target_dir, dest_folder)
        if not os.path.exists(folder_path):
            try:
                os.makedirs(folder_path)
            except Exception as e:
                print(f"Error creating folder {folder_path}: {e}")
                error_count += 1
                continue
            
        src_path = os.path.join(target_dir, filename)
        dst_path = os.path.join(folder_path, filename)
        
        try:
            # Check if destination exists
            if os.path.exists(dst_path):
                print(f"Skipping {filename}: Destination already exists.")
            else:
                shutil.move(src_path, dst_path)
                success_count += 1
        except Exception as e:
            print(f"Error moving {filename}: {e}")
            error_count += 1
            
    print(f"\nDone. Successfully moved {success_count} files. Errors: {error_count}")
else:
    print("\nNo files to move.")
