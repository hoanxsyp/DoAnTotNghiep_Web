import { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogContentText, DialogActions,
  Button, TextField, CircularProgress, MenuItem, Stack,
} from '@mui/material';
import { MODERATION_RESULT_OPTIONS } from '@/config/adminMeta';

const MAX = 500;
const GROUP_MIN = 10;

/**
 * Hộp thoại xử lý báo cáo. Tách riêng khỏi ConfirmDialog vì backend cần các trường khác nhau:
 * - Xử lý một báo cáo: `warningMessage` (bắt buộc khi có vi phạm), `moderatorResponse`, `internalNote`.
 * - Xử lý cả nhóm: `moderatorResponse` bắt buộc 10–500 ký tự (cũng là nội dung gửi chủ tin), `internalNote`.
 * Nhận callback qua props (luật F3).
 *
 * @param {boolean} open
 * @param {boolean} group  true = xử lý cả nhóm báo cáo cùng đối tượng
 * @param {string} message
 * @param {boolean} loading
 * @param {Function} onClose
 * @param {Function} onConfirm  ({ result, warningMessage, moderatorResponse, internalNote }) => void
 */
const ResolveReportDialog = ({ open, group = false, message, loading = false, onClose, onConfirm }) => {
  const [result, setResult] = useState(MODERATION_RESULT_OPTIONS[0].value);
  const [warningMessage, setWarningMessage] = useState('');
  const [moderatorResponse, setModeratorResponse] = useState('');
  const [internalNote, setInternalNote] = useState('');
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (open) {
      setResult(MODERATION_RESULT_OPTIONS[0].value);
      setWarningMessage('');
      setModeratorResponse('');
      setInternalNote('');
      setTouched(false);
    }
  }, [open]);

  const violation = result !== 'NO_VIOLATION';
  const warningMissing = !group && violation && !warningMessage.trim();
  const responseLen = moderatorResponse.trim().length;
  const responseInvalid = group
    ? responseLen < GROUP_MIN || responseLen > MAX
    : responseLen > MAX;
  const warningTooLong = warningMessage.trim().length > MAX;
  const noteTooLong = internalNote.trim().length > MAX;
  const invalid = warningMissing || warningTooLong || responseInvalid || noteTooLong;

  const handleConfirm = () => {
    setTouched(true);
    if (invalid) return;
    onConfirm({
      result,
      warningMessage: warningMessage.trim(),
      moderatorResponse: moderatorResponse.trim(),
      internalNote: internalNote.trim(),
    });
  };

  const responseLabel = group
    ? 'Phản hồi gửi người báo cáo (đồng thời là nội dung gửi chủ tin nếu có vi phạm)'
    : 'Phản hồi gửi người báo cáo (không bắt buộc)';

  return (
    <Dialog open={open} onClose={loading ? undefined : onClose} maxWidth="sm" fullWidth>
      <DialogTitle>{group ? 'Xử lý cả nhóm báo cáo' : 'Xử lý báo cáo'}</DialogTitle>
      <DialogContent>
        {message && <DialogContentText sx={{ mb: 2 }}>{message}</DialogContentText>}
        <Stack spacing={2}>
          <TextField
            select
            fullWidth
            label="Kết quả xử lý"
            value={result}
            onChange={(e) => setResult(e.target.value)}
          >
            {MODERATION_RESULT_OPTIONS.map((opt) => (
              <MenuItem key={opt.value} value={opt.value}>{opt.label}</MenuItem>
            ))}
          </TextField>

          {!group && violation && (
            <TextField
              fullWidth
              multiline
              minRows={2}
              required
              label="Nội dung cảnh báo gửi chủ tin / người bị báo cáo"
              value={warningMessage}
              onChange={(e) => setWarningMessage(e.target.value)}
              error={touched && (warningMissing || warningTooLong)}
              helperText={touched && warningMissing
                ? 'Vui lòng nhập nội dung cảnh báo'
                : `${warningMessage.trim().length}/${MAX}`}
            />
          )}

          <TextField
            fullWidth
            multiline
            minRows={2}
            required={group}
            label={responseLabel}
            value={moderatorResponse}
            onChange={(e) => setModeratorResponse(e.target.value)}
            error={touched && responseInvalid}
            helperText={touched && responseInvalid
              ? (group ? `Phản hồi từ ${GROUP_MIN} đến ${MAX} ký tự` : `Tối đa ${MAX} ký tự`)
              : `${responseLen}/${MAX}`}
          />

          <TextField
            fullWidth
            multiline
            minRows={2}
            label="Ghi chú nội bộ (chỉ kiểm duyệt viên và quản trị viên thấy)"
            value={internalNote}
            onChange={(e) => setInternalNote(e.target.value)}
            error={touched && noteTooLong}
            helperText={touched && noteTooLong ? `Tối đa ${MAX} ký tự` : `${internalNote.trim().length}/${MAX}`}
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={loading}>Hủy</Button>
        <Button
          variant="contained"
          onClick={handleConfirm}
          disabled={loading}
          startIcon={loading ? <CircularProgress size={16} color="inherit" /> : null}
        >
          Xử lý
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ResolveReportDialog;
