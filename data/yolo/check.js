const fs = require('fs/promises');
const path = require('path');

// -------------------------- 配置区域（请根据实际路径修改）--------------------------
// 三个根目录的路径（推荐使用绝对路径，或相对于当前脚本的相对路径）
const MARK_LABEL_ROOT = path.resolve(__dirname, 'mark_label'); // 存放txt文件的根目录
const PDF_IMG_ROOT = path.resolve(__dirname, 'pdf_img');     // 目标png存放根目录（需要拷贝到这里）
const PDF_IMG_ALL_ROOT = path.resolve(__dirname, 'pdf_img_all'); // 源png存放根目录（从这里拷贝）
// ----------------------------------------------------------------------------------

/**
 * 检查文件是否存在
 * @param {string} filePath - 文件路径
 * @returns {boolean} 是否存在
 */
async function fileExists(filePath) {
  try {
    await fs.access(filePath, fs.constants.F_OK);
    return true;
  } catch (err) {
    return false;
  }
}

/**
 * 处理单个子目录的txt文件与png同步
 * @param {string} subDirName - 子目录名称（mark_label、pdf_img、pdf_img_all 下的对应子目录）
 */
async function handleSubDirectory(subDirName) {
  console.log(`\n===== 开始处理子目录: ${subDirName} =====`);

  // 1. 构造当前子目录的完整路径
  const markLabelSubDir = path.join(MARK_LABEL_ROOT, subDirName); // mark_label/子目录
  const pdfImgSubDir = path.join(PDF_IMG_ROOT, subDirName);       // pdf_img/子目录（目标）
  const pdfImgAllSubDir = path.join(PDF_IMG_ALL_ROOT, subDirName); // pdf_img_all/子目录（源）

  try {
    // 2. 读取mark_label子目录下的所有文件，过滤出.txt文件
    const files = await fs.readdir(markLabelSubDir, { withFileTypes: true });
    const txtFiles = files.filter(file => file.isFile() && path.extname(file.name) === '.txt');

    if (txtFiles.length === 0) {
      console.log(`子目录 ${subDirName} 中无txt文件，跳过`);
      return;
    }

    console.log(`子目录 ${subDirName} 找到 ${txtFiles.length} 个txt文件，开始检查png...`);

    // 3. 遍历每个txt文件，检查并拷贝png
    for (const txtFile of txtFiles) {
      const txtFileName = txtFile.name;
      const fileNameWithoutExt = path.basename(txtFileName, '.txt'); // 去掉.txt后缀的文件名

      // 构造源png（pdf_img_all）和目标png（pdf_img）的路径
      const sourcePngPath = path.join(pdfImgAllSubDir, `${fileNameWithoutExt}.png`);
      const targetPngPath = path.join(pdfImgSubDir, `${fileNameWithoutExt}.png`);

      // 检查目标png是否已存在
      const targetExists = await fileExists(targetPngPath);
      if (targetExists) {
        console.log(`✅ ${txtFileName} -> 目标png已存在（${targetPngPath}），跳过`);
        continue;
      }

      // 检查源png是否存在
      const sourceExists = await fileExists(sourcePngPath);
      if (!sourceExists) {
        console.warn(`⚠️ ${txtFileName} -> 源png不存在（${sourcePngPath}），无法拷贝`);
        continue;
      }

      // 4. 确保pdf_img下的子目录存在（不存在则创建）
      await fs.mkdir(pdfImgSubDir, { recursive: true });

      // 5. 拷贝png文件（覆盖已存在的文件，避免重复判断）
      await fs.copyFile(sourcePngPath, targetPngPath);
      console.log(`📥 ${txtFileName} -> 拷贝成功：${sourcePngPath} -> ${targetPngPath}`);

    }
  } catch (err) {
    console.error(`❌ 处理子目录 ${subDirName} 时出错：`, err.message);
  }
}

/**
 * 主函数：遍历mark_label下的所有子目录，执行同步逻辑
 */
async function main() {
  console.log('=====================================');
  console.log('开始执行png同步任务...');
  console.log(`mark_label根目录：${MARK_LABEL_ROOT}`);
  console.log(`pdf_img根目录：${PDF_IMG_ROOT}`);
  console.log(`pdf_img_all根目录：${PDF_IMG_ALL_ROOT}`);
  console.log('=====================================\n');

  try {
    // 1. 检查mark_label根目录是否存在
    const markLabelExists = await fileExists(MARK_LABEL_ROOT);
    if (!markLabelExists) {
      throw new Error(`mark_label根目录不存在：${MARK_LABEL_ROOT}`);
    }

    // 2. 读取mark_label下的所有子目录（仅处理目录，忽略文件）
    const rootItems = await fs.readdir(MARK_LABEL_ROOT, { withFileTypes: true });
    const subDirs = rootItems.filter(item => item.isDirectory()).map(item => item.name);

    if (subDirs.length === 0) {
      console.log('⚠️ mark_label目录下无任何子目录，任务结束');
      return;
    }

    console.log(`找到 ${subDirs.length} 个子目录，开始逐个处理...`);

    // 3. 逐个处理子目录（串行处理，避免IO压力过大）
    for (const subDirName of subDirs) {
      await handleSubDirectory(subDirName);
    }

    console.log('\n=====================================');
    console.log('✅ 所有子目录处理完成！');
    console.log('=====================================');
  } catch (err) {
    console.error('\n❌ 任务执行失败：', err.message);
    process.exit(1); // 异常退出
  }
}

// 启动程序
main();