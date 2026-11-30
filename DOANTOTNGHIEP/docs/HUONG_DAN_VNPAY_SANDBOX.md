# Chạy VNPAY Sandbox cho WebTro

Mỗi thành viên muốn thử VNPAY trên máy mình dùng tài khoản ngrok và VNPAY Sandbox riêng. Ngrok chuyển thông báo kết quả thanh toán (IPN) từ VNPAY về Docker trên máy bạn.

## 1. Lấy tên miền và token ngrok

Đăng ký hoặc đăng nhập tại [ngrok Dashboard](https://dashboard.ngrok.com/). Vào **Domains** để lấy tên miền và **Your Authtoken** để lấy token. [Hướng dẫn ngrok](https://ngrok.com/docs/start)

## 2. Đăng ký VNPAY Sandbox

Mở [form đăng ký VNPAY Sandbox](https://sandbox.vnpayment.vn/devreg/). Điền theo mẫu dưới đây và thay `ten-cua-ban.ngrok-free.dev` bằng tên miền của bạn.

| Ô trên form | Điền |
| --- | --- |
| Tên website | `WebTro` |
| Địa chỉ Website | `https://ten-cua-ban.ngrok-free.dev` |
| IPN URL | `https://ten-cua-ban.ngrok-free.dev/api/payments/vnpay/ipn` |

Mở email từ VNPAY để kích hoạt nếu được yêu cầu, rồi lấy `vnp_TmnCode` và `vnp_HashSecret`. [Hướng dẫn VNPAY](https://sandbox.vnpayment.vn/apis/docs/gioi-thieu/)

## 3. Điền cấu hình vào .env

Nếu chưa có `.env`, copy [`.env.example`](../.env.example) thành `.env` và điền cấu hình Docker theo [README](../README.md). Trong `.env`, đổi chế độ thanh toán và điền bốn biến có sẵn.

```dotenv
PAYMENT_PROVIDER=VNPAY
VNPAY_TMN_CODE=MA_VNPAY_CUA_BAN
VNPAY_HASH_SECRET=KHOA_BI_MAT_VNPAY
NGROK_AUTHTOKEN=TOKEN_NGROK_CUA_BAN
NGROK_DOMAIN=ten-cua-ban.ngrok-free.dev
```

`NGROK_DOMAIN` chỉ điền tên miền. Giữ các khóa và token trong `.env` trên máy bạn. Nếu WebTro chạy ở cổng khác, sửa `PAYMENT_RETURN_URL` trong `.env` cho đúng địa chỉ trang kết quả trên máy.

## 4. Bật WebTro và ngrok

Mở Docker Desktop, rồi chạy hai lệnh sau trong thư mục chứa `docker-compose.yml`.

```powershell
docker compose up -d --build --wait backend frontend
docker compose --profile vnpay up -d --no-deps ngrok
```

Để kiểm tra tunnel, thay tên miền mẫu trong lệnh dưới đây rồi chạy. Nếu thấy `"RspCode":"97"`, yêu cầu thử đã đến WebTro. Mã `97` là phản hồi dự kiến vì lệnh thử gửi yêu cầu thiếu chữ ký. [Đặc tả IPN của VNPAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html)

```powershell
curl.exe -H "ngrok-skip-browser-warning: true" "https://ten-cua-ban.ngrok-free.dev/api/payments/vnpay/ipn"
```

## 5. Thanh toán thử

1. Giữ ngrok chạy. Mở WebTro tại `http://localhost` nếu dùng cổng mặc định. Đăng nhập vai trò **Chủ trọ**, vào **Gói dịch vụ → Mua gói → Thanh toán**.
2. Trên VNPAY, chọn **Thẻ nội địa và tài khoản ngân hàng → NCB**. Dùng số thẻ `9704198526191432198`, tên `NGUYEN VAN A`, ngày phát hành `07/15` và OTP `123456`. [Thẻ test chính thức của VNPAY](https://sandbox.vnpayment.vn/apis/vnpay-demo/)
3. Khi quay lại WebTro, kiểm tra trang báo **Thanh toán thành công** và gói đẩy tin đã được kích hoạt. Nếu vẫn **Đang xác nhận thanh toán**, kiểm tra ngrok đang chạy và IPN URL đã đăng ký đúng, rồi bấm **Kiểm tra lại trạng thái**.
