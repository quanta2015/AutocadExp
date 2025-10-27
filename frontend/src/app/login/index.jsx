import React, { useState, useCallback } from "react";
import { Form, Input, Button, Spin, message } from "antd";
import { useNavigate } from "react-router-dom";
import { post } from "@/util/request"; // ✅ 改这里：使用通用 post
import token from "@/util/token.js";
import * as urls from "@/constant/urls";
import "./index.less";
import logo from "@/img/logo_w.svg";

const isMobile = () => document.documentElement.clientWidth < 1000;

const Login = () => {
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const onFinish = useCallback(
    async (values) => {
      setLoading(true);
      try {
        const res = await post(urls.API_LOGIN, values); // ✅ 改这里：使用 request.post

        if (res?.code === 200) {
          // 若后端返回用户信息/令牌，建议持久化
          if (res.data) {
            token.saveUser?.(res.data);
          }
          message.success("登录成功");
          isMobile() ? navigate("/run", { replace: true }) : navigate("/", { replace: true });
        } else {
          message.error(res?.msg || "用户密码错误！");
        }
      } catch (err) {
        console.error(err);
        message.error("登录失败，请稍后再试");
      } finally {
        setLoading(false);
      }
    },
    [navigate]
  );

  const onKeyUp = (e) => {
    if (e.key === "Enter") {
      document.querySelector(".input-btn")?.click();
    }
  };

  return (
    <Spin spinning={loading}>
      <div className="g-login" onKeyUp={onKeyUp}>
        <div className="m-login">
          <div className="m-logo">
            <div className="m-title">
              <span>MAG工程报价智能标注平台</span>
            </div>
          </div>

          <div className="m-form">
            <Form layout="vertical" name="loginForm" onFinish={onFinish} autoComplete="off">
              <Form.Item label="账号" name="usr" rules={[{ required: true, message: "请输入账号！" }]}>
                <Input size="large" placeholder="请输入账号" allowClear />
              </Form.Item>

              <Form.Item label="密码" name="pwd" rules={[{ required: true, message: "请输入密码！" }]}>
                <Input.Password size="large" placeholder="请输入密码" />
              </Form.Item>

              <Form.Item>
                <Button type="primary" htmlType="submit" className="input-btn" size="large" block>
                  登 录
                </Button>
              </Form.Item>
            </Form>
          </div>
        </div>
      </div>
    </Spin>
  );
};

export default Login;
