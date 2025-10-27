// utils/request.js
import axios from "axios";
import { message } from "antd";

/**
 * 创建Axios实例
 */
const service = axios.create({
  baseURL: process.env.NODE_ENV === "production" ? "/api" : "/dev-api", // 根据环境变量设置基础URL
  timeout: 10000, // 请求超时时间
  withCredentials: false // 是否携带cookie
});

/**
 * 处理请求头配置
 * @param {Object} config 请求配置
 * @returns {Object} 处理后的配置
 */
const handleRequestHeader = (config) => {
  // 设置默认Content-Type
  if (!config.headers["Content-Type"]) {
    if (config.method === "post" || config.method === "POST") {
      config.headers["Content-Type"] = "application/json; charset=utf-8";
    } else {
      config.headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8";
    }
  }

  // 其他自定义请求头处理
  config.headers["X-Requested-With"] = "XMLHttpRequest";

  return config;
};

/**
 * 处理认证信息（Token）
 * @param {Object} config 请求配置
 * @returns {Object} 处理后的配置
 */
const handleAuth = (config) => {
  // 从localStorage获取token，您也可以根据实际情况从Vuex、Redux或cookie中获取
  const token = localStorage.getItem("token") || sessionStorage.getItem("token") || "";

  if (token) {
    config.headers["Authorization"] = `Bearer ${token}`;
    // 或者根据后端要求使用其他格式
    // config.headers['Authorization'] = `Token ${token}`;
    // config.headers['X-Token'] = token;
  }

  return config;
};

/**
 * 处理网络错误
 * @param {Number} errStatus 错误状态码
 */
const handleNetworkError = (errStatus) => {
  let errMessage = "未知错误";

  if (errStatus) {
    switch (errStatus) {
      case 400:
        errMessage = "错误的请求";
        break;
      case 401:
        errMessage = "未授权，请重新登录";
        // 清除token并跳转到登录页
        localStorage.removeItem("token");
        sessionStorage.removeItem("token");
        window.location.href = "/login";
        break;
      case 403:
        errMessage = "拒绝访问";
        break;
      case 404:
        errMessage = "请求错误，未找到该资源";
        break;
      case 405:
        errMessage = "请求方法未允许";
        break;
      case 408:
        errMessage = "请求超时";
        break;
      case 500:
        errMessage = "服务器端出错";
        break;
      case 501:
        errMessage = "网络未实现";
        break;
      case 502:
        errMessage = "网络错误";
        break;
      case 503:
        errMessage = "服务不可用";
        break;
      case 504:
        errMessage = "网络超时";
        break;
      case 505:
        errMessage = "HTTP版本不支持该请求";
        break;
      default:
        errMessage = `其他连接错误 --${errStatus}`;
    }
  } else {
    errMessage = "无法连接到服务器！";
  }

  message.error(errMessage);
};

/**
 * 处理认证错误（业务错误码）
 * @param {String} errno 错误码
 * @returns {Boolean} 是否处理成功
 */
const handleAuthError = (errno) => {
  const authErrMap = {
    10031: "登录失效，需要重新登录",
    10032: "您太久没登录，请重新登录~",
    10033: "账户未绑定角色，请联系管理员绑定角色",
    10034: "该用户未注册，请联系管理员注册用户",
    10035: "code无法获取对应第三方平台用户",
    10036: "该账户未关联员工，请联系管理员做关联",
    10037: "账号已无效",
    10038: "账号未找到"
  };

  if (authErrMap[errno]) {
    message.error(authErrMap[errno]);
    // 授权错误，登出账户
    localStorage.removeItem("token");
    sessionStorage.removeItem("token");
    window.location.href = "/login";
    return false;
  }

  return true;
};

/**
 * 处理通用错误
 * @param {String} errno 错误码
 * @param {String} errmsg 错误消息
 * @returns {Boolean} 是否处理成功
 */
const handleGeneralError = (errno, errmsg) => {
  if (errno !== "0" && errno !== 0) {
    message.error(errmsg || "操作失败");
    return false;
  }
  return true;
};

/**
 * 请求拦截器
 */
service.interceptors.request.use(
  (config) => {
    // 在发送请求之前做些什么
    config = handleRequestHeader(config);
    config = handleAuth(config);

    // 显示loading动画（如果需要）
    // showLoading();

    return config;
  },
  (error) => {
    // 对请求错误做些什么
    console.error("请求配置错误:", error);
    return Promise.reject(error);
  }
);

/**
 * 响应拦截器
 */
service.interceptors.response.use(
  (response) => {
    // 隐藏loading动画（如果需要）
    // hideLoading();

    // 2xx范围内的状态码都会触发该函数
    const { data, status } = response;

    if (status !== 200) {
      return Promise.reject(new Error("请求失败"));
    }

    // 处理业务错误码
    if (data.errno !== undefined) {
      handleAuthError(data.errno.toString());
      handleGeneralError(data.errno, data.errmsg);
    }

    return data;
  },
  (error) => {
    // 隐藏loading动画（如果需要）
    // hideLoading();

    // 超出2xx范围的状态码都会触发该函数
    if (error.response) {
      // 请求已发出，但服务器响应的状态码不在2xx范围内
      handleNetworkError(error.response.status);
    } else {
      // 请求未发出，如网络错误、超时等
      message.error("网络异常，请检查您的网络连接");
    }

    return Promise.reject(error);
  }
);

/**
 * 通用请求方法
 * @param {Object} options 请求配置
 * @returns {Promise} Promise对象
 */
const request = (options) => {
  return service(options);
};

/**
 * GET请求
 * @param {String} url 请求地址
 * @param {Object} params 请求参数
 * @param {Object} config 其他配置
 * @returns {Promise} Promise对象
 */
const get = (url, params = {}, config = {}) => {
  return service({
    method: "get",
    url,
    params,
    ...config
  });
};

/**
 * POST请求
 * @param {String} url 请求地址
 * @param {Object} data 请求数据
 * @param {Object} config 其他配置
 * @returns {Promise} Promise对象
 */
const post = (url, data = {}, config = {}) => {
  return service({
    method: "post",
    url,
    data,
    ...config
  });
};

/**
 * PUT请求
 * @param {String} url 请求地址
 * @param {Object} data 请求数据
 * @param {Object} config 其他配置
 * @returns {Promise} Promise对象
 */
const put = (url, data = {}, config = {}) => {
  return service({
    method: "put",
    url,
    data,
    ...config
  });
};

/**
 * DELETE请求
 * @param {String} url 请求地址
 * @param {Object} params 请求参数
 * @param {Object} config 其他配置
 * @returns {Promise} Promise对象
 */
const del = (url, params = {}, config = {}) => {
  return service({
    method: "delete",
    url,
    params,
    ...config
  });
};

/**
 * 上传文件请求
 * @param {String} url 请求地址
 * @param {FormData} formData 表单数据
 * @param {Object} config 其他配置
 * @returns {Promise} Promise对象
 */
const upload = (url, formData, config = {}) => {
  return service({
    method: "post",
    url,
    data: formData,
    headers: {
      "Content-Type": "multipart/form-data"
    },
    ...config
  });
};

export default service;
export { request, get, post, put, del, upload, handleNetworkError, handleAuthError, handleGeneralError };
