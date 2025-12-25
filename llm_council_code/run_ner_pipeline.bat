@echo off
echo ========================================
echo 🚀 启动食用油NER处理程序
echo 📁 输入文件: key_products_new_202511271016.csv
echo 🎯 输出文件: final_results_with_cache.csv
echo 💾 缓存文件: ner_cache.json
echo ========================================
echo.

python ner_pipeline_simple.py
echo.
echo ========================================
echo ✅ 处理完成！
echo 按任意键退出...
pause > nul