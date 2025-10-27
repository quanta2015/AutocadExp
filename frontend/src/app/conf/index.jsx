import React, { useState, useEffect } from "react";
import dayjs from "dayjs";
import { Spin, Input, Checkbox, Form, message, Button, Modal } from "antd";
import { PlusOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import styles from "./index.module.less";
import { get, post } from "@/util/request";

const Conf = ({ mainStore }) => {
  const navigate = useNavigate();

  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        // const response = await post(urls.API_USER_LIST);
        // console.log("用户数据:", response);
        // setUser(response.data || []);
      } catch (error) {
        console.error("请求失败:", error);
        message.error("获取用户列表失败");
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  return (
    <Spin spinning={loading}>
      <div className={styles.gConf}>
        <div className={styles.mConf}>
          <div className={styles.mFun}>
            <Button type="primary" icon={<PlusOutlined />} className="input-btn">
              添加用户
            </Button>
          </div>

          <div className={styles.mList}>
            <div className={styles.mRow}>
              <span>序号</span>
              <span>账号</span>
              <span>用户名</span>
              <span>密码</span>
            </div>

            {user.map((item, i) => (
              <div className={styles.mRow} key={i}>
                <span>{item.id}</span>
                <span>{item.usr}</span>
                <span>{item.name}</span>
                <span>{item.pwd}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </Spin>
  );
};

export default Conf;
