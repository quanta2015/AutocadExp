const fs = require('fs');
const path = require('path');

function compactDiffWithSubdir(dir1, dir2) {
    function getFilesWithSubdir(dir) {
        const files = new Map();
        
        function scan(currentDir, relativePath = '') {
            for (const item of fs.readdirSync(currentDir)) {
                const fullPath = path.join(currentDir, item);
                if (fs.statSync(fullPath).isDirectory()) {
                    scan(fullPath, relativePath ? path.join(relativePath, item) : item);
                } else {
                    const fileName = path.parse(item).name;
                    const subdir = relativePath || '.';
                    if (!files.has(fileName)) {
                        files.set(fileName, new Set());
                    }
                    files.get(fileName).add(subdir);
                }
            }
        }
        
        scan(dir);
        return files;
    }

    const files1 = getFilesWithSubdir(dir1);
    const files2 = getFilesWithSubdir(dir2);

    const only1 = new Map([...files1].filter(([k]) => !files2.has(k)));
    const only2 = new Map([...files2].filter(([k]) => !files1.has(k)));

    console.log(`【${path.basename(dir1)} 特有文件】:`);
    for (const [file, subdirs] of only1) {
        console.log(`${file} [${[...subdirs].join(', ')}]`);
    }

    console.log(`\n【${path.basename(dir2)} 特有文件】:`);
    for (const [file, subdirs] of only2) {
        console.log(`${file} [${[...subdirs].join(', ')}]`);
    }
}

// 使用
compactDiffWithSubdir('./pdf_img', './mark_label');