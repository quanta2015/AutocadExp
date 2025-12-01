import React, { useState, useEffect } from "react";
import { Pagination } from "antd";
import { get, post } from "@/util/request";
import * as urls from "@/constant/urls";
import s from "./index.module.less";
import { API_SERVER } from "@/constant/apis";

// API服务函数
const markService = {
  // 创建数据
  async createMark(data) {
    return await post(urls.API_MARK_CREATE, data);
  },

  // 更新数据
  async updateMark(id, data) {
    return await post(urls.API_MARK_UPDATE, { id, ...data });
  },

  // 删除数据
  async deleteMark(id) {
    return await post(urls.API_MARK_DELETE, { id });
  }
};

const MarkManager = () => {
  const [marks, setMarks] = useState([]);
  const [editingMark, setEditingMark] = useState(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [loading, setLoading] = useState(false);

  // 分页状态
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);

  // 加载数据
  useEffect(() => {
    loadMarks();
  }, []);

  const loadMarks = async () => {
    setLoading(true);
    try {
      const r = await get(urls.API_MARK_LIST);
      const data = r.data || [];
      setMarks(data);
      setTotal(data.length);
    } catch (error) {
      console.error("加载数据失败:", error);
    } finally {
      setLoading(false);
    }
  };

  // 获取当前页的数据
  const getCurrentPageData = () => {
    const startIndex = (currentPage - 1) * pageSize;
    const endIndex = startIndex + pageSize;
    return marks.slice(startIndex, endIndex);
  };

  // 处理分页变化
  const handlePageChange = (page, size) => {
    setCurrentPage(page);
    if (size !== pageSize) {
      setPageSize(size);
      setCurrentPage(1); // 当每页大小改变时，回到第一页
    }
  };

  // 开始编辑
  const handleEdit = (mark) => {
    setEditingMark({ ...mark });
    setIsEditing(true);
    setIsCreating(false);
  };

  // 开始创建
  const handleCreate = () => {
    setEditingMark({
      cls: 1,
      label: "",
      name: "",
      clr: "#007bff", // 默认颜色
      price: 0,
      icon: "",
      desc: ""
    });
    setIsCreating(true);
    setIsEditing(false);
  };

  // 取消操作 - 添加ESC键支持
  const handleCancel = () => {
    setEditingMark(null);
    setIsEditing(false);
    setIsCreating(false);
  };

  // ESC键关闭功能
  useEffect(() => {
    const handleEscKey = (event) => {
      if (event.keyCode === 27 && (isEditing || isCreating)) {
        handleCancel();
      }
    };

    if (isEditing || isCreating) {
      document.addEventListener("keydown", handleEscKey);
      // 禁止背景滚动
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "unset";
    }

    return () => {
      document.removeEventListener("keydown", handleEscKey);
      document.body.style.overflow = "unset";
    };
  }, [isEditing, isCreating]);

  // 保存数据
  const handleSave = async () => {
    if (!editingMark) return;

    setLoading(true);
    try {
      if (isCreating) {
        await markService.createMark(editingMark);
      } else {
        await markService.updateMark(editingMark.id, editingMark);
      }

      await loadMarks(); // 重新加载数据
      handleCancel();
    } catch (error) {
      console.error("保存失败:", error);
    } finally {
      setLoading(false);
    }
  };

  // 删除数据
  const handleDelete = async (id) => {
    if (!window.confirm("确定要删除这条记录吗？")) return;

    setLoading(true);
    try {
      await markService.deleteMark(id);
      await loadMarks();
      // 如果删除后当前页没有数据，且不是第一页，则跳转到前一页
      const currentPageData = getCurrentPageData();
      if (currentPageData.length === 0 && currentPage > 1) {
        setCurrentPage(currentPage - 1);
      }
    } catch (error) {
      console.error("删除失败:", error);
    } finally {
      setLoading(false);
    }
  };

  // 处理输入变化
  const handleInputChange = (field, value) => {
    setEditingMark((prev) => ({
      ...prev,
      [field]:
        field === "cls" || field === "price"
          ? field === "price"
            ? parseFloat(value) || 0
            : parseInt(value) || 1
          : value
    }));
  };

  // 颜色显示组件
  const ColorDisplay = ({ color }) => {
    if (!color) return null;

    return (
      <div className={s.colorDisplay}>
        <div className={s.colorBlock} style={{ backgroundColor: color }} title={color} />
        <span className={s.colorText}>{color}</span>
      </div>
    );
  };

  const currentPageData = getCurrentPageData();

  if (loading && marks.length === 0) {
    return <div className={s.loading}>加载中...</div>;
  }

  return (
    <div className={s.markManager}>
      <div className={s.header}>
        <h2>Mark 数据管理</h2>
        <button className={s.btnPrimary} onClick={handleCreate}>
          添加新记录
        </button>
      </div>

      {/* 编辑/创建表单 - 使用绝对定位覆盖层 */}
      {(isEditing || isCreating) && (
        <div className={s.modalOverlay} onClick={handleCancel}>
          <div className={s.editFormModal} onClick={(e) => e.stopPropagation()}>
            <div className={s.modalHeader}>
              <h3>{isCreating ? "创建新记录" : "编辑记录"}</h3>
              <button className={s.closeButton} onClick={handleCancel} aria-label="关闭">
                ×
              </button>
            </div>

            <div className={s.formGrid}>
              <div className={s.formGroup}>
                <label>分类 (cls):</label>
                <input
                  type="number"
                  value={editingMark.cls}
                  onChange={(e) => handleInputChange("cls", e.target.value)}
                />
              </div>
              <div className={s.formGroup}>
                <label>标签 (label):</label>
                <input
                  type="text"
                  value={editingMark.label}
                  onChange={(e) => handleInputChange("label", e.target.value)}
                  maxLength={10}
                />
              </div>
              <div className={s.formGroup}>
                <label>名称 (name):</label>
                <input
                  type="text"
                  value={editingMark.name}
                  onChange={(e) => handleInputChange("name", e.target.value)}
                  maxLength={50}
                />
              </div>
              <div className={s.formGroup}>
                <label>颜色 (clr):</label>
                <div className={s.colorInputGroup}>
                  <input
                    type="color"
                    value={editingMark.clr || "#007bff"}
                    onChange={(e) => handleInputChange("clr", e.target.value)}
                    className={s.colorPicker}
                  />
                  <input
                    type="text"
                    value={editingMark.clr}
                    onChange={(e) => handleInputChange("clr", e.target.value)}
                    maxLength={10}
                    placeholder="#FFFFFF"
                  />
                </div>
              </div>
              <div className={s.formGroup}>
                <label>价格 (price):</label>
                <input
                  type="number"
                  step="0.01"
                  value={editingMark.price}
                  onChange={(e) => handleInputChange("price", e.target.value)}
                />
              </div>
              <div className={`${s.formGroup} ${s.fullWidth}`}>
                <label>图标 (icon):</label>
                <input
                  type="text"
                  value={editingMark.icon}
                  onChange={(e) => handleInputChange("icon", e.target.value)}
                  maxLength={100}
                />
              </div>
              <div className={`${s.formGroup} ${s.fullWidth}`}>
                <label>描述 (desc):</label>
                <textarea
                  value={editingMark.desc}
                  onChange={(e) => handleInputChange("desc", e.target.value)}
                  maxLength={200}
                  rows={3}
                />
              </div>
            </div>
            <div className={s.formActions}>
              <button className={s.btnSecondary} onClick={handleCancel}>
                取消
              </button>
              <button className={s.btnPrimary} onClick={handleSave} disabled={loading}>
                {loading ? "保存中..." : "保存"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 数据表格 */}
      <div className={s.tableContainer}>
        <table className={s.marksTable}>
          <thead>
            <tr>
              <th>ID</th>
              <th>分类</th>
              <th>标签</th>
              <th>名称</th>
              <th>颜色</th>
              <th>价格</th>
              <th>图标</th>
              <th>描述</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {currentPageData.map((mark) => (
              <tr key={mark.id}>
                <td>{mark.id}</td>
                <td>{mark.cls}</td>
                <td>{mark.label}</td>
                <td>{mark.name}</td>
                <td>
                  <ColorDisplay color={mark.clr} />
                </td>
                <td>¥{mark.price}</td>
                <td>
                  <img
                    src={`${API_SERVER}/icon/${String(mark.cls).padStart(2, "0")}.png`}
                    alt={mark.name}
                    className={s.iconPreview}
                  />
                </td>
                <td className={s.descCell}>{mark.desc}</td>
                <td>
                  <button className={s.btnEdit} onClick={() => handleEdit(mark)}>
                    编辑
                  </button>
                  <button className={s.btnDelete} onClick={() => handleDelete(mark.id)}>
                    删除
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* 分页组件 */}
        {marks.length > 0 && (
          <div className={s.paginationContainer}>
            <Pagination
              current={currentPage}
              pageSize={pageSize}
              total={total}
              onChange={handlePageChange}
              showTotal={(total, range) => `第 ${range[0]}-${range[1]} 条，共 ${total} 条记录`}
            />
          </div>
        )}

        {marks.length === 0 && !loading && <div className={s.noData}>暂无数据</div>}
      </div>
    </div>
  );
};

export default MarkManager;
