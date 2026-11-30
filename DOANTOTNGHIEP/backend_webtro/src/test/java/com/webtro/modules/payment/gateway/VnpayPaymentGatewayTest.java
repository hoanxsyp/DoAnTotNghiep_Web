package com.webtro.modules.payment.gateway;

import com.webtro.config.properties.AppProperties;
import com.webtro.common.enums.PaymentStatus;
import com.webtro.constant.ErrorCode;
import com.webtro.exception.BusinessException;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatIllegalArgumentException;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class VnpayPaymentGatewayTest {

    private static final Instant CREATED_AT = Instant.parse("2026-11-29T03:00:00Z");
    private static final Instant EXPIRES_AT = Instant.parse("2026-11-29T03:30:00Z");
    private static final String TRANSACTION_CODE = "WT20261129ABC123";

    @Test
    void createsSignedUrlWithEncodedParametersInVnpayOrder() {
        PaymentInitResult result = gateway().createPayment(TRANSACTION_CODE, new BigDecimal("10000.00"),
                "127.0.0.1", CREATED_AT, EXPIRES_AT);

        assertThat(result.getTransactionCode()).isEqualTo(TRANSACTION_CODE);
        assertThat(result.getPaymentUrl())
                .startsWith("https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=1000000&")
                .contains("&vnp_CreateDate=20261129100000&", "&vnp_ExpireDate=20261129103000&")
                .endsWith("&vnp_SecureHash=fa65c871c7fce037d6e390647141372ca1d70a833c970253964e91c7db18f507c58"
                        + "cc1911efdcea2b29069977fe3764f5865c3cd397d9f7dc645a36a122c1455");
    }

    @Test
    void rejectsAmountsBelowVnpayMinimumOrOutsideItsPrecision() {
        VnpayPaymentGateway gateway = gateway();
        for (String value : new String[]{"4999", "5000.001", "10000000000"}) {
            assertThatIllegalArgumentException().isThrownBy(() -> gateway.createPayment(TRANSACTION_CODE,
                    new BigDecimal(value), "127.0.0.1", CREATED_AT, EXPIRES_AT));
        }
    }

    @Test
    void verifiesSignedIpnAndRequiresBothSuccessCodes() {
        VnpayPaymentGateway gateway = gateway();
        var verified = gateway.verifyIpn(successIpn());
        assertThat(verified.getTransactionCode()).isEqualTo(TRANSACTION_CODE);
        assertThat(verified.getStatus()).isEqualTo(PaymentStatus.SUCCESS);
        assertThat(verified.getAmount()).isEqualByComparingTo("10000");
        assertThat(verified.getPaidAt()).isEqualTo(Instant.parse("2026-11-29T03:05:00Z"));

        Map<String, String> failed = successIpn();
        failed.put("vnp_TransactionStatus", "02");
        failed.put("vnp_SecureHash", "cd9c5bbd45b4429e04152de1a14c90aabcf6492a745a20690dfa174b28feb242ee"
                + "6620e9d0e459d4dc302b6575998d0291f9253c8a40bfac312f22e11dae8285");
        assertThat(gateway.verifyIpn(failed).getStatus()).isEqualTo(PaymentStatus.FAILED);
    }

    @Test
    void rejectsTamperedIpnOrAnIpnForAnotherMerchant() {
        Map<String, String> tampered = successIpn();
        tampered.put("vnp_Amount", "2000000");
        assertInvalidSignature(gateway(), tampered);

        AppProperties properties = merchantProperties();
        properties.getPayment().getVnpay().setTmnCode("TESTVNP2");
        assertInvalidSignature(new VnpayPaymentGateway(properties), successIpn());
    }

    private static void assertInvalidSignature(VnpayPaymentGateway gateway, Map<String, String> params) {
        assertThatThrownBy(() -> gateway.verifyIpn(params)).isInstanceOfSatisfying(BusinessException.class,
                ex -> assertThat(ex.getErrorCode()).isEqualTo(ErrorCode.PAYMENT_SIGNATURE_INVALID));
    }

    private static Map<String, String> successIpn() {
        return new HashMap<>(Map.of(
                "vnp_Amount", "1000000",
                "vnp_OrderInfo", "Thanh toan goi",
                "vnp_PayDate", "20261129100500",
                "vnp_ResponseCode", "00",
                "vnp_TmnCode", "TESTVNP1",
                "vnp_TransactionNo", "14226112",
                "vnp_TransactionStatus", "00",
                "vnp_TxnRef", TRANSACTION_CODE,
                "vnp_SecureHash", "79186dfac44eda788a893fd86262e347184e31ed48e4b1d8af4a33364d22e20290"
                        + "69cc0762cf97c6fb004eecafbba9c2f888af368d3dc2066401486d39dc060a"));
    }

    private VnpayPaymentGateway gateway() {
        return new VnpayPaymentGateway(merchantProperties());
    }

    private static AppProperties merchantProperties() {
        AppProperties properties = new AppProperties();
        properties.getPayment().getVnpay().setTmnCode("TESTVNP1");
        properties.getPayment().getVnpay().setHashSecret("sandbox-test-secret");
        return properties;
    }
}
