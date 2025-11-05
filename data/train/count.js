const fs = require('fs');
const path = require('path');

/**
 * 统计YOLO标注文件夹中每个类别的数量
 * @param {string} folderPath - 标注文件夹路径
 * @returns {Object} 类别统计结果
 */
function countYoloClasses(folderPath) {
    const classCount = {};
    let totalFiles = 0;
    let totalAnnotations = 0;

    /**
     * 递归遍历文件夹
     */
    function traverseDirectory(dirPath) {
        try {
            const items = fs.readdirSync(dirPath);
            
            for (const item of items) {
                const fullPath = path.join(dirPath, item);
                const stat = fs.statSync(fullPath);
                
                if (stat.isDirectory()) {
                    // 如果是文件夹，递归遍历
                    traverseDirectory(fullPath);
                } else if (stat.isFile() && path.extname(item).toLowerCase() === '.txt') {
                    // 如果是txt文件，处理标注
                    processAnnotationFile(fullPath);
                }
            }
        } catch (error) {
            console.error(`读取文件夹错误: ${dirPath}`, error.message);
        }
    }

    /**
     * 处理单个标注文件
     */
    function processAnnotationFile(filePath) {
        try {
            const content = fs.readFileSync(filePath, 'utf8');
            const lines = content.split('\n').filter(line => line.trim() !== '');
            
            if (lines.length > 0) {
                totalFiles++;
                totalAnnotations += lines.length;
                
                for (const line of lines) {
                    const parts = line.trim().split(/\s+/);
                    if (parts.length >= 5) {
                        const classId = parts[0];
                        classCount[classId] = (classCount[classId] || 0) + 1;
                    }
                }
            }
        } catch (error) {
            console.error(`处理文件错误: ${filePath}`, error.message);
        }
    }

    // 检查文件夹是否存在
    if (!fs.existsSync(folderPath)) {
        throw new Error(`文件夹不存在: ${folderPath}`);
    }

    console.log(`开始统计YOLO标注文件: ${folderPath}`);
    console.log('=' .repeat(50));
    
    // 开始遍历
    traverseDirectory(folderPath);
    
    return {
        classCount,
        totalFiles,
        totalAnnotations,
        uniqueClasses: Object.keys(classCount).length
    };
}

/**
 * 格式化输出统计结果
 */
function printStatistics(result) {
    const { classCount, totalFiles, totalAnnotations, uniqueClasses } = result;
    
    console.log(`处理标注文件: ${totalFiles}个`);
    console.log(`总标注框数量: ${totalAnnotations}个`);
    console.log(`唯一类别数量: ${uniqueClasses}个`);
    console.log('=' .repeat(50));
    
    // 按类别ID排序输出
    const sortedClasses = Object.keys(classCount).sort((a, b) => parseInt(a) - parseInt(b));
    
    for (const classId of sortedClasses) {
        console.log(`类别 ${classId}: ${classCount[classId]} 个标注框`);
    }
    
    console.log('-' .repeat(30));
    
    // // 计算百分比
    // if (totalAnnotations > 0) {
    //     console.log('类别分布比例:');
    //     for (const classId of sortedClasses) {
    //         const percentage = ((classCount[classId] / totalAnnotations) * 100).toFixed(2);
    //         console.log(`类别 ${classId}: ${percentage}%`);
    //     }
    // }
}

/**
 * 保存统计结果到文件
 */
function saveStatisticsToFile(result, outputPath) {
    try {
        const output = {
            timestamp: new Date().toISOString(),
            statistics: result
        };
        
        fs.writeFileSync(outputPath, JSON.stringify(output, null, 2), 'utf8');
        console.log(`\n统计结果已保存到: ${outputPath}`);
    } catch (error) {
        console.error('保存文件错误:', error.message);
    }
}

// 主函数
function main() {
    const folderPath = './mark_label'; // 修改为您的标注文件夹路径
    const outputFile = './class_statistics.json'; // 统计结果输出文件
    
    try {
        // 执行统计
        const result = countYoloClasses(folderPath);
        
        // 输出结果到控制台
        printStatistics(result);
        
        // 保存结果到文件
        // saveStatisticsToFile(result, outputFile);
        
    } catch (error) {
        console.error('程序执行错误:', error.message);
        process.exit(1);
    }
}

// 如果直接运行此文件，执行主函数
if (require.main === module) {
    main();
}

// 导出函数，方便其他模块使用
module.exports = {
    countYoloClasses,
    printStatistics
};