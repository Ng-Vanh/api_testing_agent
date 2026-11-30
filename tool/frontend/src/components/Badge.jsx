import React from 'react';
const states = { queued: 'Đang chờ', running: 'Đang chạy', completed: 'Hoàn tất', failed: 'Đã dừng do lỗi', cancelled: 'Đã hủy' };
export function Badge({ value }) {
  return <span className={`badge ${String(value).toLowerCase()}`}>{states[value] || value || 'Chưa có kết quả'}</span>;
}
