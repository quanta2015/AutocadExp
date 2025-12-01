import { Suspense, lazy, useEffect } from "react";
import { BrowserRouter as Router, Routes, Route, Navigate } from "react-router-dom";
import Nav from "@component/Nav";
import { Spin } from "antd";
import token from "@/util/token";

import { useSetAtom } from "jotai";
const Login = lazy(() => import("./app/login"));
const Index = lazy(() => import("./app/index"));
const Mark = lazy(() => import("./app/mark"));
// const Conf = lazy(() => import("./app/conf"));

const Loading = () => (
  <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100vh" }}>
    <Spin size="large" />
  </div>
);

// 统一的登录判断（根据你的 token 工具调整）
const isLoggedIn = () => {
  if (typeof token?.loadUser === "function") return !!token.loadUser();
  if (typeof token?.get === "function") return !!token.get();
  return !!localStorage.getItem("AUTH_TOKEN");
};

// 受保护路由包装
const RequireAuth = ({ children }) => {
  if (!isLoggedIn()) {
    return <Navigate to="/login" replace />;
  }
  return children;
};

function App() {
  return (
    <Router>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            path="/*"
            element={
              // <RequireAuth>
              <Layout />
              // </RequireAuth>
            }
          />
        </Routes>
      </Suspense>
    </Router>
  );
}

const Layout = () => {
  return (
    <div className="app-root">
      <Nav />
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route index element={<Index />} />
          <Route path="mark" element={<Mark />} />
          {/* <Route path="conf" element={<Conf />} /> */}
          {/* 未匹配到走首页（可按需改 404） */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </div>
  );
};

export default App;
