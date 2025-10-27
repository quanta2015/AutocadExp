// config/advancedMulterConfig.js
const multer = require('multer');
const path = require('path');
const fs = require('fs');
const config = require('./config');

/**
 * 高级Multer配置
 * 支持环境变量和更灵活的设置
 */
class MulterConfig {
  constructor() {
    this.initStorage();
  }

  initStorage() {
    this.storage = multer.diskStorage({
      destination: this.handleDestination.bind(this),
      filename: this.handleFilename.bind(this)
    });
  }

  /**
   * 处理文件存储路径
   */
  handleDestination(req, file, cb) {
    const destPath = config.upload.destination;
    
    // 确保目录存在
    if (!fs.existsSync(destPath)) {
      fs.mkdirSync(destPath, { recursive: true });
    }
    
    cb(null, destPath);
  }

  /**
   * 处理文件名
   */
  handleFilename(req, file, cb) {
    const originalName = this.sanitizeFilename(file.originalname);
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    const fileId = Math.random().toString(36).substr(2, 9);
    const ext = path.extname(originalName);
    const name = path.basename(originalName, ext);
    
    const filename = `${timestamp}_${fileId}_${name}${ext}`;
    cb(null, filename);
  }

  /**
   * 清理文件名中的特殊字符
   */
  sanitizeFilename(filename) {
    try {
      // 处理中文文件名
      const decodedName = Buffer.from(filename, 'latin1').toString('utf8');
      return decodedName.replace(/[^a-zA-Z0-9\u4e00-\u9fa5._-]/g, '_');
    } catch (error) {
      return filename.replace(/[^a-zA-Z0-9._-]/g, '_');
    }
  }

  /**
   * 文件类型验证
   */
  fileFilter(req, file, cb) {
    const allowedTypes = config.upload.allowedMimeTypes;
    
    if (allowedTypes.includes(file.mimetype)) {
      cb(null, true);
    } else {
      cb(new Error(`不支持的文件类型: ${file.mimetype}. 仅支持: ${allowedTypes.join(', ')}`));
    }
  }

  /**
   * 获取单文件上传实例
   */
  getSingleUpload(fieldName = 'pdf') {
    return multer({
      storage: this.storage,
      limits: {
        fileSize: config.upload.maxFileSize
      },
      fileFilter: this.fileFilter.bind(this)
    }).single(fieldName);
  }

  /**
   * 获取多文件上传实例
   */
  getMultiUpload(fieldName = 'files', maxCount = 5) {
    return multer({
      storage: this.storage,
      limits: {
        fileSize: config.upload.maxFileSize,
        files: maxCount
      },
      fileFilter: this.fileFilter.bind(this)
    }).array(fieldName, maxCount);
  }
}

module.exports = new MulterConfig();