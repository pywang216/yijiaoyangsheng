// 本阶段只在本地调试 V2；切换 cloud 前须先部署 V2 后端，不要上传当前代码覆盖 V1 体验版。
const API_MODE = 'local'; // 'local' | 'cloud'
const LOCAL_BASE_URL = 'http://127.0.0.1:8000'; // 开发者工具模拟器访问本机 FastAPI
const CLOUD_ENV_ID = 'cloud1-d4gon6ovtf6047d12';
const CLOUD_SERVICE = 'jiaxiao-api';

module.exports = { API_MODE, LOCAL_BASE_URL, CLOUD_ENV_ID, CLOUD_SERVICE };
