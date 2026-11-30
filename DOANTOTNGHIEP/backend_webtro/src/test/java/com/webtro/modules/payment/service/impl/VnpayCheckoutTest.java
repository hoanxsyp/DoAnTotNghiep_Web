package com.webtro.modules.payment.service.impl;

import com.webtro.common.enums.ListingStatus;
import com.webtro.common.enums.PaymentMethod;
import com.webtro.common.enums.PaymentStatus;
import com.webtro.config.properties.AppProperties;
import com.webtro.constant.ConfigKey;
import com.webtro.exception.ForbiddenException;
import com.webtro.modules.admin.service.SystemConfigService;
import com.webtro.modules.payment.dto.request.CreatePaymentRequest;
import com.webtro.modules.payment.entity.Payment;
import com.webtro.modules.payment.entity.PromotionPackage;
import com.webtro.modules.payment.gateway.VnpayPaymentGateway;
import com.webtro.modules.payment.mapper.PaymentMapper;
import com.webtro.modules.payment.repository.PaymentRepository;
import com.webtro.modules.payment.repository.PromotionPackageRepository;
import com.webtro.modules.payment.repository.PromotionSubscriptionRepository;
import com.webtro.modules.payment.service.PromotionService;
import com.webtro.modules.payment.spi.ListingPromotionGateway;
import com.webtro.security.RateLimitService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class VnpayCheckoutTest {

    @Mock private PaymentRepository payments;
    @Mock private PromotionPackageRepository packages;
    @Mock private PromotionSubscriptionRepository subscriptions;
    @Mock private PromotionService promotions;
    @Mock private ListingPromotionGateway listings;
    @Mock private SystemConfigService config;
    @Mock private RateLimitService rateLimit;
    @Mock private StringRedisTemplate redis;
    @Mock private ValueOperations<String, String> values;
    private PaymentServiceImpl service;

    @BeforeEach
    void setUp() {
        AppProperties properties = new AppProperties();
        properties.getPayment().setProvider("VNPAY");
        properties.getPayment().getVnpay().setTmnCode("TESTVNP1");
        properties.getPayment().getVnpay().setHashSecret("sandbox-test-secret");
        service = new PaymentServiceImpl(payments, packages, subscriptions, null, new PaymentMapper(), null,
                promotions, null, new VnpayPaymentGateway(properties), listings, config, null, rateLimit,
                null, null, redis, properties, null);
    }

    @Test
    void usesConfiguredGatewayAndReturnsTheRedirectForAnIdempotentRetry() {
        String key = "94cee68f-7e72-4ea2-a36e-c788bf613095";
        String redisKey = "payment:idem:2:" + key;
        BigDecimal price = new BigDecimal("10000.00");
        PromotionPackage pkg = PromotionPackage.builder().id(4L).name("Gói thử").price(price).isActive(true).build();
        when(redis.opsForValue()).thenReturn(values);
        when(values.setIfAbsent(redisKey, "IN_PROGRESS", 35, TimeUnit.MINUTES)).thenReturn(true).thenReturn(false);
        when(config.getInt(ConfigKey.PAYMENT_ORDER_EXPIRY_MINUTES)).thenReturn(30);
        when(listings.getForPromotion(3L)).thenReturn(
                new ListingPromotionGateway.PromotableListing(3L, 2L, "Tin thử", ListingStatus.ACTIVE));
        when(subscriptions.findByListingIdAndStatusAndDeletedAtIsNull(any(), any())).thenReturn(List.of());
        when(packages.findByIdAndDeletedAtIsNull(4L)).thenReturn(Optional.of(pkg));
        when(packages.findById(4L)).thenReturn(Optional.of(pkg));
        when(promotions.resolveCoupon(null, 2L, 4L, price)).thenReturn(
                new PromotionService.CouponResolution(null, null, BigDecimal.ZERO, price));
        when(payments.save(any(Payment.class))).thenAnswer(call -> {
            Payment payment = call.getArgument(0);
            payment.setId(1L);
            payment.setCreatedAt(Instant.now());
            when(payments.findByTransactionCodeAndDeletedAtIsNull(payment.getTransactionCode()))
                    .thenReturn(Optional.of(payment));
            when(values.get(redisKey)).thenReturn(payment.getTransactionCode());
            return payment;
        });
        CreatePaymentRequest request = CreatePaymentRequest.builder().listingId(3L).packageId(4L)
                .returnUrl("http://localhost:5173/quan-ly/thanh-toan/ket-qua").build();

        var created = service.createPayment(request, 2L, key, "127.0.0.1");
        var retried = service.createPayment(request, 2L, key, "127.0.0.1");

        assertThat(created.getPaymentMethod()).isEqualTo("VNPAY");
        assertThat(created.getStatus()).isEqualTo("PENDING");
        assertThat(created.getPaymentUrl()).startsWith("https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?")
                .contains("vnp_TxnRef=" + created.getTransactionCode());
        assertThat(retried.getPaymentUrl()).isEqualTo(created.getPaymentUrl());
        verify(payments).save(any(Payment.class));
    }

    @Test
    void transactionLookupAppliesTheSameOwnershipCheckAsPaymentDetail() {
        Payment payment = Payment.builder().userId(2L).status(PaymentStatus.PENDING).build();
        when(payments.findByTransactionCodeAndDeletedAtIsNull("WTTEST")).thenReturn(Optional.of(payment));

        assertThatThrownBy(() -> service.getPaymentByTransactionCode("WTTEST", 3L, false))
                .isInstanceOf(ForbiddenException.class);
    }
}
