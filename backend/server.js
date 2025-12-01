// app.js
const express = require("express");
const multer = require("multer");
const path = require("path");
const mysql = require("mysql2");
const fs = require("fs");
const cors = require("cors");

// 导入处理模块
const { processProjectAsync } = require("./process");
const { upload } = require("./config/multerConfig");

const app = express();
// 解析 application/json
app.use(express.json());

// 解析 application/x-www-form-urlencoded
app.use(express.urlencoded({ extended: true }));

app.use(cors());
app.use(express.static(__dirname + "/"));

// MySQL数据库连接池
const db = mysql.createPool({
  host: "localhost",
  user: "root",
  password: "liyangtom",
  database: "cad",
  connectionLimit: 10,
  waitForConnections: true,
  queueLimit: 0
});

// 测试数据库连接
db.getConnection((err, connection) => {
  if (err) {
    console.error("MySQL连接错误:", err);
    return;
  }
  console.log("成功连接到MySQL数据库");
  connection.release();
});

// 创建工程接口
app.post("/api/projects", upload.single("pdf"), async (req, res) => {
  try {
    const { name } = req.body;
    const pdfPath = req.file.path;
    const [result] = await db.promise().query("INSERT INTO projects (name, pdf_path) VALUES (?, ?)", [name, pdfPath]);
    const projectId = result.insertId;

    // 异步处理PDF转换和检测
    const ret = await processProjectAsync(projectId, pdfPath, db);

    // console.log('debug',ret)

    res.status(200).json({
      success: true,
      id: projectId,
      pngUrl: ret.pngUrl, // 例如：/images/page_001.png
      detections: ret.detections // [[x1,y1,x2,y2,score,cls], ...]
    });
  } catch (error) {
    console.error("工程创建错误:", error);
    res.status(500).json({
      success: false,
      message: "服务器内部错误"
    });
  }
});

// 工程状态查询接口
app.get("/api/projects", async (req, res) => {
  console.log("=== 查询接口被调用 ===");
  try {
    const [results] = await db.promise().query(
      `SELECT 
          p.id, 
          p.name, 
          p.status, 
          p.png_path, 
          DATE_FORMAT(p.created_at, '%Y-%m-%d %H:%i') AS created_at,
          COUNT(d.id) AS detection_count 
      FROM projects p
      LEFT JOIN detections d ON p.id = d.project_id 
      GROUP BY p.id;`
    );
    if (results.length === 0) {
      return res.status(404).json({ error: "工程不存在" });
    }

    // 构造返回数据
    const response = {
      // id: project.id,
      // status: project.status,
      // imageUrl: project.png_path ? `/images/${path.basename(project.png_path)}` : null,
      data: results
    };

    res.json(response);
  } catch (error) {
    console.error("查询工程状态错误:", error);
    res.status(500).json({ error: "服务器内部错误" });
  }
});

app.get("/api/project", async (req, res) => {
  try {
    const projectId = req.query.id;
    if (!projectId) {
      return res.status(400).json({ error: "缺少项目ID参数" });
    }

    // 查询项目信息及其关联的检测数据
    const [results] = await db.promise().query(
      `SELECT 
        p.id, 
        p.name, 
        p.png_path,
        p.status,
        DATE_FORMAT(p.created_at, '%Y-%m-%d %H:%i') as created_at,
        COALESCE(
          JSON_ARRAYAGG(
            JSON_OBJECT(
              'id', d.id,
              'x1', d.x1,
              'y1', d.y1,
              'x2', d.x2,
              'y2', d.y2,
              'score', d.score,
              'cls', d.cls
            )
          ),
          JSON_ARRAY()
        ) AS data
      FROM projects p
      LEFT JOIN detections d ON p.id = d.project_id
      WHERE p.id = ?
      GROUP BY p.id`,
      [projectId]
    );

    if (results.length === 0) {
      return res.status(404).json({ error: "工程不存在" });
    }

    // 处理结果 - 不再需要手动解析JSON
    const projectData = results[0];

    // 如果data字段是字符串，则解析为对象（某些驱动可能需要）
    // 如果已经是对象，则直接使用
    let dataArray = projectData.data;
    if (typeof dataArray === "string") {
      try {
        dataArray = JSON.parse(dataArray);
      } catch (e) {
        console.error("解析JSON失败:", e);
        dataArray = [];
      }
    }

    // 确保data是数组类型
    if (!Array.isArray(dataArray)) {
      dataArray = [];
    }

    // 构造返回数据
    const response = {
      id: projectData.id,
      name: projectData.name,
      png_path: projectData.png_path,
      status: projectData.status,
      created_at: projectData.created_at,
      data: dataArray
    };

    res.json(response);
  } catch (error) {
    console.error("查询工程状态错误:", error);
    res.status(500).json({ error: "服务器内部错误" });
  }
});

app.get("/api/marks", async (req, res) => {
  try {
    const [results] = await db.promise().query(
      `SELECT 
          p.id, 
          p.cls,
          p.label, 
          p.name, 
          p.clr,
          p.price,
          p.icon,
          p.desc
      FROM mark p;`
    );
    if (results.length === 0) {
      return res.status(404).json({ error: "标注不存在" });
    }

    res.json({
      data: results
    });
  } catch (error) {
    console.error("查询标注错误:", error);
    res.status(500).json({ error: "服务器内部错误" });
  }
});

// 保存检测结果接口
app.post("/api/detection/save", async (req, res) => {
  try {
    const { id, detections } = req.body;
    if (!id || !detections) {
      return res.status(400).json({ error: "缺少项目ID或检测数据" });
    }

    // 清除旧检测数据
    await db.promise().query("DELETE FROM detections WHERE project_id = ?", [id]);

    // 如果没有检测数据，直接返回成功
    if (detections.length === 0) {
      return res.status(200).json({ success: true, message: "检测结果保存成功" });
    }

    // 批量插入新检测数据
    const placeholders = detections.map(() => "(?, ?, ?, ?, ?, ?, ?)").join(", ");
    const values = detections.flatMap((d) => [id, d.x1, d.y1, d.x2, d.y2, d.score, d.cls]);

    await db
      .promise()
      .query(`INSERT INTO detections (project_id, x1, y1, x2, y2, score, cls) VALUES ${placeholders}`, values);

    res.status(200).json({ success: true, message: "检测结果保存成功" });
  } catch (error) {
    console.error("保存检测结果错误:", error);
    res.status(500).json({ success: false, message: "服务器内部错误" });
  }
});

// 删除项目接口
app.post("/api/project/delete", async (req, res) => {
  console.log("=== 删除接口被调用 ===");
  console.log("请求体:", req.body);
  console.log("请求头:", req.headers);

  const connection = await db.promise().getConnection();
  try {
    await connection.beginTransaction();
    const { id } = req.body;

    if (!id) {
      return res.status(400).json({
        success: false,
        message: "项目ID不能为空"
      });
    }

    // 1. 查询项目信息，获取文件路径
    const [projects] = await connection.query("SELECT pdf_path, png_path FROM projects WHERE id = ?", [id]);

    if (projects.length === 0) {
      return res.status(404).json({
        success: false,
        message: "项目不存在"
      });
    }

    const project = projects[0];
    const filesToDelete = [];

    // 收集要删除的文件路径
    if (project.pdf_path) {
      filesToDelete.push(project.pdf_path);
    }
    if (project.png_path) {
      filesToDelete.push(project.png_path);
    }

    // 2. 删除detections表中的相关记录
    await connection.query("DELETE FROM detections WHERE project_id = ?", [id]);

    // 3. 删除projects表中的记录
    await connection.query("DELETE FROM projects WHERE id = ?", [id]);

    // 4. 提交事务
    await connection.commit();

    // 5. 删除物理文件（在事务提交后执行，避免事务回滚但文件已删除的情况）
    for (const filePath of filesToDelete) {
      try {
        if (filePath && (await fileExists(filePath))) {
          await fs.unlink(filePath);
          console.log(`已删除文件: ${filePath}`);
        }
      } catch (fileError) {
        // 文件删除失败不影响主要逻辑，只记录日志
        console.error(`删除文件失败: ${filePath}`, fileError);
      }
    }

    res.json({
      success: true,
      message: "项目删除成功"
    });
  } catch (error) {
    // 回滚事务
    await connection.rollback();

    console.error("删除项目错误:", error);
    res.status(500).json({
      success: false,
      message: "服务器内部错误"
    });
  } finally {
    connection.release();
  }
});

// 辅助函数：检查文件是否存在
async function fileExists(filePath) {
  try {
    await fs.access(filePath);
    return true;
  } catch {
    return false;
  }
}

app.listen(3000, () => {
  console.log("后端服务器运行在端口3000");
});
