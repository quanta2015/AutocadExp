// projectProcessor.js
const fs = require("fs");
const path = require("path");
const { PythonShell } = require("python-shell");
const { exec } = require("child_process");

// const CONVERT_APP = "pdf_converter.py";
const CONVERT_APP = "convert.py";
const DETECT_APP = "predict.py";
const PY_BIN = "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3";

// const PY_BIN = process.env.PYTHON || "/usr/bin/python3";

/**
 * 异步处理工程的主要函数
 * @param {number} projectId - 工程ID
 * @param {string} pdfPath - PDF文件路径
 * @param {object} db - 数据库连接对象
 * @returns {Promise<void>}
 */
async function processProjectAsync(projectId, pdfPath, db) {
  let connection;

  try {
    connection = await db.promise().getConnection();
    console.log(`开始处理工程 ${projectId}, PDF路径: ${pdfPath}`);

    // 先标记 processing
    await connection.query("UPDATE projects SET status = ? WHERE id = ?", ["processing", projectId]);

    // 1. PDF -> PNG
    console.log(`调用 convertPdfToPng...`);
    const pngUrl = await convertPdfToPng(pdfPath, projectId);
    console.log(`PDF转PNG成功，PNG路径: ${pngUrl}`);

    if (!fs.existsSync(pngUrl)) {
      throw new Error(`转换后的PNG文件不存在: ${pngUrl}`);
    }

    const pathForDatabase = path.basename(pngUrl); // 只存文件名，配合 /images 静态资源
    await connection.query("UPDATE projects SET png_path = ? WHERE id = ?", [pathForDatabase, projectId]);
    console.log(`数据库已更新 PNG 路径: ${pathForDatabase}`);

    // 2. 调用 Python 程序进行检测
    console.log(`调用 Python 检测程序...`);
    const detections = await runPythonDetection(pngUrl);
    console.log(`检测完成，共检测到 ${detections.length} 个目标`);

    // 3. 将检测结果存入数据库
    if (detections.length > 0) {
      const detectionValues = detections.map((det) => [
        projectId,
        det[0], // x1
        det[1], // y1
        det[2], // x2
        det[3], // y2
        det[4], // score
        det[5] // cls
      ]);

      await connection.query("INSERT INTO detections (project_id, x1, y1, x2, y2, score, cls) VALUES ?", [
        detectionValues
      ]);
      console.log(`已存入 ${detectionValues.length} 条检测记录`);

      return {
        pngUrl,
        detections: detectionValues
      };
    }

    // 更新状态为 completed
    await connection.query("UPDATE projects SET status = ? WHERE id = ?", ["completed", projectId]);
    console.log(`工程 ${projectId} 已完成`);
  } catch (error) {
    console.error(`工程 ${projectId} 处理失败:`, error);
    if (connection) {
      await connection.query("UPDATE projects SET status = ? WHERE id = ?", ["error", projectId]);
    }
    throw error; // 重新抛出错误，让调用者处理
  } finally {
    if (connection) connection.release();
  }
}

async function runPythonDetection(pngUrl) {
  return new Promise((resolve, reject) => {
    const pythonScriptPath = path.join(__dirname, DETECT_APP);
    const modelPath = path.join(__dirname, "model", "best.pt");

    if (!fs.existsSync(pythonScriptPath)) return reject(new Error(`Python 脚本不存在: ${pythonScriptPath}`));
    if (!fs.existsSync(modelPath)) return reject(new Error(`模型文件不存在: ${modelPath}`));
    if (!fs.existsSync(pngUrl)) return reject(new Error(`PNG 文件不存在: ${pngUrl}`));

    // 强制CPU以避免无GPU环境异常；阈值在脚本里已下调到0.10
    const command = `${PY_BIN} "${pythonScriptPath}" --model "${modelPath}" --image "${pngUrl}" --conf 0.7 --iou 0.6 --imgsz-cap 1536 --tile 640 --overlap 0.3`;

    // console.log(`执行命令: ${command}`);
    exec(command, { maxBuffer: 10 * 1024 * 1024 }, (error, stdout, stderr) => {
      if (error) {
        console.error(`Python 脚本执行错误: ${error.message}`);
        console.error(`标准错误输出: ${stderr}`);
        return reject(new Error(stderr || error.message));
      }
      // if (stderr) console.warn(`[PY-STDERR]\n${stderr}`);

      const txt = stdout.trim();
      // 仅取最后一行（防守式处理偶尔混入的空行）
      const lastLine = txt.split(/\r?\n/).pop() || "[]";
      try {
        const dets = JSON.parse(lastLine);
        // dets: Array<[x1,y1,x2,y2,score,cls]>
        resolve(Array.isArray(dets) ? dets : []);
      } catch (e) {
        console.error("解析JSON失败:", e, "\nstdout=\n", stdout);
        resolve([]); // 不让流程崩，返回空
      }
    });
  });
}

/**
 * PDF转PNG函数
 * @param {string} pdfPath - PDF文件路径
 * @param {number} projectId - 工程ID
 * @returns {Promise<string>} PNG文件路径
 */
async function convertPdfToPng(pdfPath, projectId) {
  return new Promise((resolve, reject) => {
    console.log(`[DEBUG] 开始PDF转换: ${pdfPath} -> 项目ID: ${projectId}`);

    const outputDir = path.join("converted", String(projectId));
    const options = {
      mode: "text",
      pythonOptions: ["-u"], // 无缓冲
      pythonPath: PY_BIN, // 需要的话改成你的解释器绝对路径
      scriptPath: __dirname,
      args: [pdfPath, outputDir],
      timeout: 300000
    };

    const pyshell = new PythonShell(CONVERT_APP, options);

    let lastLine = null;

    pyshell.on("message", (msg) => {
      // Python stdout 的每一行都会到这里
      console.log("[PY-STDOUT]", msg);
      lastLine = msg;
    });

    pyshell.end((err, code, signal) => {
      if (err) {
        if (String(err.message || "").includes("ModuleNotFoundError")) {
          return reject(new Error("未安装 PyMuPDF，请先执行：pip install pymupdf"));
        }
        if (String(err.message || "").includes("timed out")) {
          return reject(new Error(`PDF转换超时（${options.timeout}ms），文件可能过大或转换卡住`));
        }
        return reject(err);
      }

      if (!lastLine) {
        return reject(new Error("Python脚本执行成功但未返回路径（stdout 为空），请检查脚本是否 print 了绝对路径"));
      }

      const cleanPath = String(lastLine).trim();
      if (!cleanPath) {
        return reject(new Error("Python脚本返回了空字符串路径"));
      }

      if (!fs.existsSync(cleanPath)) {
        return reject(new Error(`转换后的PNG文件不存在: ${cleanPath}`));
      }

      console.log(`[SUCCESS] PDF转PNG完成: ${cleanPath}`);
      resolve(cleanPath);
    });
  });
}

/**
 * 运行目标检测函数
 * @param {string} pngUrl - PNG图片路径
 * @returns {Promise<object>} 检测结果
 */
async function runDetection(pngUrl) {
  return new Promise((resolve, reject) => {
    const options = {
      mode: "json",
      pythonOptions: ["-u"],
      scriptPath: __dirname,
      args: [pngUrl]
    };

    PythonShell.run("detector.py", options, (err, results) => {
      if (err) reject(err);
      else resolve(results[0]); // 返回检测结果数组
    });
  });
}

// 导出函数
module.exports = {
  processProjectAsync,
  convertPdfToPng,
  runDetection
};
