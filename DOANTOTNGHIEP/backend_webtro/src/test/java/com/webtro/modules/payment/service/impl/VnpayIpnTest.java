package com.webtro.modules.payment.service.impl;

import com.webtro.common.enums.PaymentMethod;
import com.webtro.common.enums.PaymentStatus;
import com.webtro.modules.payment.controller.VnpayIpnController;
import com.webtro.modules.payment.dto.request.PaymentCallbackRequest;
import com.webtro.modules.payment.entity.Payment;
import com.webtro.modules.payment.entity.PromotionSubscription;
import com.webtro.modules.payment.gateway.VnpayPaymentGateway;
import com.webtro.modules.payment.repository.PaymentRepository;
import com.webtro.modules.payment.repository.PromotionPackageRepository;
import com.webtro.modules.payment.repository.PromotionSubscriptionRepository;
import com.webtro.modules.payment.spi.ListingPromotionGateway;
import com.webtro.modules.admin.service.SystemConfigService;
import com.webtro.modules.notification.service.NotificationService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@ExtendWith(MockitoExtension.class)
class VnpayIpnTest {

    private static final String ENDPOINT = "/api/payments/vnpay/ipn";
    private static final String REFERENCE = "WT20261129ABC123";

    @Mock private VnpayPaymentGateway gateway;
    @Mock private PaymentRepository payments;
    @Mock private PromotionPackageRepository packages;
    @Mock private PromotionSubscriptionRepository subscriptions;
    @Mock private ListingPromotionGateway listings;
    @Mock private SystemConfigService config;
    @Mock private NotificationService notifications;
    @Mock private ApplicationEventPublisher events;
    @Mock private com.webtro.modules.payment.mapper.PromotionSubscriptionMapper subscriptionMapper;
    @InjectMocks private PaymentServiceImpl service;

    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        mvc = MockMvcBuilders.standaloneSetup(new VnpayIpnController(service)).build();
    }

    @Test
    void registersPaymentOnceAndAcknowledgesDuplicate() throws Exception {
        Payment payment = order(PaymentMethod.VNPAY, "10000");
        when(payments.lockByTransactionCode(REFERENCE)).thenReturn(Optional.of(payment));
        mockVerifiedIpn();
        when(subscriptions.save(any(PromotionSubscription.class))).thenAnswer(call -> call.getArgument(0));

        mvc.perform(get(ENDPOINT).param("vnp_TxnRef", REFERENCE))
                .andExpect(status().isOk()).andExpect(jsonPath("$.RspCode").value("00"))
                .andExpect(jsonPath("$.Message").exists());
        mvc.perform(get(ENDPOINT).param("vnp_TxnRef", REFERENCE))
                .andExpect(status().isOk()).andExpect(jsonPath("$.RspCode").value("02"));

        assertThat(payment.getStatus()).isEqualTo(PaymentStatus.SUCCESS);
        assertThat(payment.getGatewayTxnRef()).isEqualTo("14226112");
        verify(payments).save(payment);
        verify(subscriptions).save(any(PromotionSubscription.class));
        verify(listings).applyPromotion(eq(3L), anyInt(), any(Instant.class));
    }

    @Test
    void rejectsWrongAmountAndOtherProvider() throws Exception {
        when(payments.lockByTransactionCode(REFERENCE)).thenReturn(
                Optional.of(order(PaymentMethod.VNPAY, "20000")),
                Optional.of(order(PaymentMethod.SANDBOX, "10000")));
        mockVerifiedIpn();

        mvc.perform(get(ENDPOINT).param("vnp_TxnRef", REFERENCE))
                .andExpect(status().isOk()).andExpect(jsonPath("$.RspCode").value("04"));
        mvc.perform(get(ENDPOINT).param("vnp_TxnRef", REFERENCE))
                .andExpect(status().isOk()).andExpect(jsonPath("$.RspCode").value("01"));
        verify(payments, never()).save(any(Payment.class));
    }

    @Test
    void rejectsDuplicateQueryParameter() throws Exception {
        mvc.perform(get(ENDPOINT).param("vnp_TxnRef", REFERENCE, "ANOTHER"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.RspCode").value("97"));
        verify(payments, never()).lockByTransactionCode(any());
    }

    private void mockVerifiedIpn() {
        when(gateway.verifyIpn(Map.of("vnp_TxnRef", REFERENCE))).thenReturn(PaymentCallbackRequest.builder()
                .transactionCode(REFERENCE).amount(new BigDecimal("10000"))
                .status(PaymentStatus.SUCCESS).gatewayTransactionId("14226112")
                .paidAt(Instant.parse("2026-11-29T03:05:00Z")).build());
    }

    private Payment order(PaymentMethod method, String amount) {
        return Payment.builder().id(1L).userId(2L).listingId(3L).packageId(4L)
                .transactionCode(REFERENCE).paymentMethod(method).status(PaymentStatus.PENDING)
                .finalAmount(new BigDecimal(amount)).build();
    }
}
