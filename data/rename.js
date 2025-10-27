const fs = require("fs");
const path = require("path");

const imgFromDir = "../data/pdf_img"; // 源数据目录
const labFromDir = "../data/mark_label"; // 源数据目录
const imgToDir = "./datasets/images"; // 目标图片目录
const labToDir = "./datasets/labels"; // 目标标签目录

function copyAndRename(fromDir, toDir, extList) {
  // 确保目标目录存在
  if (!fs.existsSync(toDir)) {
    fs.mkdirSync(toDir, { recursive: true });
    console.log(`创建目标目录: ${toDir}`);
  }

  try {
    const items = fs.readdirSync(fromDir);
    const folders = items.filter((item) => {
      const itemPath = path.join(fromDir, item);
      return fs.statSync(itemPath).isDirectory();
    });

    let totalProcessed = 0;

    folders.forEach((folder) => {
      const folderPath = path.join(fromDir, folder);
      try {
        const files = fs.readdirSync(folderPath);

        const filesList = files.filter((file) => {
          const ext = path.extname(file).toLowerCase();
          return extList.includes(ext);
        });

        console.log(`文件夹 "${folder}" 中找到 ${filesList.length} 个文件`);

        // 处理每个图片文件
        filesList.forEach((file) => {
          const oldPath = path.join(folderPath, file);
          const fileNameWithoutExt = path.basename(file, path.extname(file));
          const newName = fileNameWithoutExt.split(".")[0];
          const extension = path.extname(file);

          // 生成新文件名：文件夹名_原文件名.扩展名
          const newFileName = `${folder}_${newName}${extension}`;
          const newPath = path.join(toDir, newFileName);

          try {
            // 使用copyFileSync进行文件拷贝（而不是移动）
            fs.copyFileSync(oldPath, newPath);
            console.log(`✓ 成功拷贝: ${file} → ${newFileName}`);
            totalProcessed++;
          } catch (error) {
            console.error(`✗ 拷贝文件失败: ${file}`, error.message);
          }
        });
      } catch (error) {
        console.error(`处理文件夹 "${folder}" 时出错:`, error.message);
      }
    });

    console.log(`\n处理完成！共成功拷贝 ${totalProcessed} 个图片文件到 ${toDir} 目录`);
  } catch (error) {
    console.error("读取data目录失败:", error.message);
  }
}

// 执行处理
copyAndRename(imgFromDir, imgToDir, [".png"]);
copyAndRename(labFromDir, labToDir, [".txt"]);
