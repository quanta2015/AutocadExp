// config/config.js
const path = require('path');

/**
 * 应用配置文件
 * 支持不同环境的配置管理
 */
const config = {
  development: {
    upload: {
      destination: 'uploads/',
      maxFileSize: 50 * 1024 * 1024, // 50MB
      allowedMimeTypes: ['application/pdf']
    },
    server: {
      port: 3000
    }
  },
  production: {
    upload: {
      destination: '/var/www/uploads/',
      maxFileSize: 100 * 1024 * 1024, // 100MB
      allowedMimeTypes: ['application/pdf']
    },
    server: {
      port: process.env.PORT || 3000
    }
  }
};

// 根据环境变量获取当前配置
const env = process.env.NODE_ENV || 'development';
const currentConfig = config[env];

// 确保上传目录存在
const fs = require('fs');
const uploadDir = currentConfig.upload.destination;
if (!fs.existsSync(uploadDir)) {
  fs.mkdirSync(uploadDir, { recursive: true });
}

module.exports = currentConfig;