// config/multerConfig.js
const multer = require('multer');
const path = require('path');

/**
 * Multer 配置文件
 * 负责文件上传的存储配置和验证规则
 */
const storage = multer.diskStorage({
  destination: function (req, file, cb) {
    cb(null, 'uploads/');
  },
  filename: function (req, file, cb) {
    // 生成时间戳
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    const hours = String(now.getHours()).padStart(2, '0');
    const minutes = String(now.getMinutes()).padStart(2, '0');
    const timestamp = `${year}${month}${day}${hours}${minutes}`;
    
    // 处理中文文件名
    let originalName;
    try {
      originalName = Buffer.from(file.originalname, 'latin1').toString('utf8');
    } catch (error) {
      originalName = file.originalname;
    }
    
    // 获取文件扩展名
    const ext = path.extname(originalName);
    const baseName = path.basename(originalName, ext);
    
    // 新文件名格式：时间戳_原文件名.扩展名
    const newFileName = `${timestamp}_${baseName}${ext}`;
    cb(null, newFileName);
  }
});

/**
 * 文件过滤器 - 可选配置
 * 可以添加文件类型验证等逻辑
 */
const fileFilter = (req, file, cb) => {
  // 示例：只允许PDF文件
  if (file.mimetype === 'application/pdf') {
    cb(null, true);
  } else {
    cb(new Error('只支持PDF文件格式'), false);
  }
};

/**
 * 创建并配置multer实例
 */
const upload = multer({
  storage: storage,
  limits: { 
    fileSize: 50 * 1024 * 1024 // 50MB限制
  }
  // fileFilter: fileFilter // 可选：启用文件类型过滤
});

/**
 * 多文件上传配置示例
 */
const multiUpload = multer({
  storage: storage,
  limits: {
    fileSize: 50 * 1024 * 1024,
    files: 5 // 最大文件数量
  }
});

module.exports = {
  upload,
  multiUpload,
  storage
};