package com.webtro.modules.payment.gateway;

import com.webtro.config.properties.AppProperties;
import com.webtro.common.enums.PaymentStatus;
import com.webtro.constant.ErrorCode;
import com.webtro.exception.BusinessException;
import com.webtro.modules.payment.dto.request.PaymentCallbackRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.math.BigDecimal;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.time.format.ResolverStyle;
import java.util.HexFormat;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;
import java.util.stream.Collectors;

/** Tạo URL chuyển hướng thanh toán PAY 2.1.0 cho VNPAY Sandbox. */
@Component
@RequiredArgsConstructor
public class VnpayPaymentGateway {

    private static final String PAY_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html";
    private static final String HMAC_ALGORITHM = "HmacSHA512";
    private static final BigDecimal MIN_AMOUNT_VND = BigDecimal.valueOf(5_000);
    private static final DateTimeFormatter TIMESTAMP = DateTimeFormatter
            .ofPattern("uuuuMMddHHmmss", Locale.ROOT)
            .withResolverStyle(ResolverStyle.STRICT)
            .withZone(ZoneOffset.ofHours(7));

    private final AppProperties appProperties;

    public PaymentInitResult createPayment(String transactionCode, BigDecimal amount, String clientIp,
                                           Instant createdAt, Instant expiresAt) {
        AppProperties.Payment payment = appProperties.getPayment();
        AppProperties.Vnpay vnpay = payment.getVnpay();
        if (vnpay.getTmnCode().isBlank() || vnpay.getHashSecret().isBlank()) {
            throw new IllegalStateException("Chưa cấu hình thông tin kết nối VNPAY Sandbox");
        }
        if (transactionCode == null || !transactionCode.matches("[A-Za-z0-9]{1,100}")) {
            throw new IllegalArgumentException("Mã giao dịch VNPAY không hợp lệ");
        }
        if (clientIp == null || clientIp.isBlank() || clientIp.length() > 45) {
            throw new IllegalArgumentException("Địa chỉ IP thanh toán không hợp lệ");
        }
        if (!expiresAt.isAfter(createdAt)) {
            throw new IllegalArgumentException("Thời hạn thanh toán phải sau thời điểm tạo giao dịch");
        }

        Map<String, String> params = new TreeMap<>();
        params.put("vnp_Amount", encodeAmount(amount));
        params.put("vnp_Command", "pay");
        params.put("vnp_CreateDate", TIMESTAMP.format(createdAt));
        params.put("vnp_CurrCode", "VND");
        params.put("vnp_ExpireDate", TIMESTAMP.format(expiresAt));
        params.put("vnp_IpAddr", clientIp);
        params.put("vnp_Locale", "vn");
        params.put("vnp_OrderInfo", "Thanh toan goi day tin " + transactionCode);
        params.put("vnp_OrderType", "other");
        params.put("vnp_ReturnUrl", payment.getReturnUrl());
        params.put("vnp_TmnCode", vnpay.getTmnCode());
        params.put("vnp_TxnRef", transactionCode);
        params.put("vnp_Version", "2.1.0");

        String query = encodeParams(params);
        return PaymentInitResult.builder()
                .transactionCode(transactionCode)
                .paymentUrl(PAY_URL + "?" + query + "&vnp_SecureHash=" + sign(query, vnpay.getHashSecret()))
                .build();
    }

    public PaymentCallbackRequest verifyIpn(Map<String, String> params) {
        AppProperties.Vnpay config = appProperties.getPayment().getVnpay();
        String receivedHash = params.getOrDefault("vnp_SecureHash", "");
        if (config.getHashSecret().isBlank() || config.getTmnCode().isBlank()
                || !receivedHash.matches("[0-9a-fA-F]{128}")) {
            throw new BusinessException(ErrorCode.PAYMENT_SIGNATURE_INVALID);
        }
        Map<String, String> signedParams = new TreeMap<>();
        params.forEach((name, value) -> {
            if (name.startsWith("vnp_") && !name.equals("vnp_SecureHash")
                    && !name.equals("vnp_SecureHashType") && !value.isEmpty()) {
                signedParams.put(name, value);
            }
        });
        byte[] expected = HexFormat.of().parseHex(sign(encodeParams(signedParams), config.getHashSecret()));
        if (!MessageDigest.isEqual(expected, HexFormat.of().parseHex(receivedHash))
                || !config.getTmnCode().equals(signedParams.get("vnp_TmnCode"))) {
            throw new BusinessException(ErrorCode.PAYMENT_SIGNATURE_INVALID);
        }

        String ref = signedParams.getOrDefault("vnp_TxnRef", "");
        String amount = signedParams.getOrDefault("vnp_Amount", "");
        String response = signedParams.getOrDefault("vnp_ResponseCode", "");
        String status = signedParams.getOrDefault("vnp_TransactionStatus", "");
        String providerRef = signedParams.getOrDefault("vnp_TransactionNo", "");
        if (!ref.matches("[A-Za-z0-9]{1,100}")) {
            throw new BusinessException(ErrorCode.PAYMENT_NOT_FOUND);
        }
        if (!amount.matches("[0-9]{1,12}")) {
            throw new BusinessException(ErrorCode.PAYMENT_AMOUNT_MISMATCH);
        }
        if (!response.matches("[0-9]{2}") || !status.matches("[0-9]{2}")
                || !providerRef.matches("[0-9]{1,15}")) {
            throw new BusinessException(ErrorCode.VALIDATION_FAILED);
        }

        PaymentStatus outcome = "00".equals(response) && "00".equals(status)
                ? PaymentStatus.SUCCESS : PaymentStatus.FAILED;
        if ("24".equals(response)) {
            outcome = PaymentStatus.CANCELLED;
        }
        Instant paidAt = null;
        if (outcome == PaymentStatus.SUCCESS) {
            try {
                paidAt = LocalDateTime.parse(signedParams.getOrDefault("vnp_PayDate", ""), TIMESTAMP)
                        .toInstant(ZoneOffset.ofHours(7));
            } catch (DateTimeParseException ex) {
                throw new BusinessException(ErrorCode.VALIDATION_FAILED, "Thời điểm thanh toán VNPAY không hợp lệ", ex);
            }
        }
        return PaymentCallbackRequest.builder()
                .transactionCode(ref)
                .gatewayTransactionId(providerRef)
                .amount(new BigDecimal(amount).movePointLeft(2))
                .status(outcome)
                .responseCode(response)
                .responseMessage("VNPAY response " + response + ", transaction status " + status)
                .paidAt(paidAt)
                .build();
    }

    private static String encodeParams(Map<String, String> sortedParams) {
        return sortedParams.entrySet().stream()
                .map(entry -> entry.getKey() + "=" + URLEncoder.encode(entry.getValue(), StandardCharsets.UTF_8))
                .collect(Collectors.joining("&"));
    }

    private static String encodeAmount(BigDecimal amount) {
        Objects.requireNonNull(amount, "Cần có số tiền thanh toán");
        BigDecimal scaled = amount.movePointRight(2).stripTrailingZeros();
        if (amount.compareTo(MIN_AMOUNT_VND) < 0 || scaled.scale() > 0
                || scaled.precision() - scaled.scale() > 12) {
            throw new IllegalArgumentException("Số tiền nằm ngoài phạm vi VNPAY hỗ trợ");
        }
        return scaled.toPlainString();
    }

    private static String sign(String query, String secret) {
        try {
            Mac mac = Mac.getInstance(HMAC_ALGORITHM);
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), HMAC_ALGORITHM));
            return HexFormat.of().formatHex(mac.doFinal(query.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("Không ký được URL thanh toán VNPAY", e);
        }
    }
}
