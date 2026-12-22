import axiosClient from './axiosClient';
import { unwrap } from './apiHelper';

/**
 * API báo cáo vi phạm — phía người dùng (khớp docs/03 mục 4.8). Chỉ gọi HTTP + bóc envelope (luật F2).
 */
const reportApi = {
  // Backend chỉ nhận multipart/form-data (kèm ảnh bằng chứng tùy chọn), không nhận JSON.
  create: (payload) => {
    const formData = new FormData();
    Object.entries(payload).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') formData.append(key, value);
    });
    return unwrap(axiosClient.post('/reports', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }));
  },
  getMyReports: (params) => unwrap(axiosClient.get('/reports/my', { params })),
};

export default reportApi;
