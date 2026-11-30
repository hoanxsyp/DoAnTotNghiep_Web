package com.webtro.modules.payment.controller;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.webtro.exception.BusinessException;
import com.webtro.modules.payment.service.PaymentService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Slf4j
@RestController
@RequiredArgsConstructor
public class VnpayIpnController {

    private final PaymentService paymentService;

    @GetMapping("/api/payments/vnpay/ipn")
    public IpnResponse receive(@RequestParam MultiValueMap<String, String> params) {
        boolean duplicated = params.entrySet().stream()
                .anyMatch(param -> param.getKey().startsWith("vnp_") && param.getValue().size() != 1);
        if (duplicated) {
            return new IpnResponse("97", "Invalid signature");
        }

        try {
            if (paymentService.handleVnpayIpn(params.toSingleValueMap()).isAlreadyProcessed()) {
                return new IpnResponse("02", "Order already confirmed");
            }
            return new IpnResponse("00", "Confirm Success");
        } catch (BusinessException ex) {
            return switch (ex.getErrorCode()) {
                case PAYMENT_SIGNATURE_INVALID -> new IpnResponse("97", "Invalid signature");
                case PAYMENT_NOT_FOUND -> new IpnResponse("01", "Order not found");
                case PAYMENT_AMOUNT_MISMATCH -> new IpnResponse("04", "Invalid amount");
                case PAYMENT_ALREADY_PROCESSED -> new IpnResponse("02", "Order already confirmed");
                default -> internalError(ex);
            };
        } catch (RuntimeException ex) {
            return internalError(ex);
        }
    }

    private IpnResponse internalError(RuntimeException ex) {
        log.error("Không xử lý được IPN VNPAY", ex);
        return new IpnResponse("99", "Unknown error");
    }

    public record IpnResponse(@JsonProperty("RspCode") String code, @JsonProperty("Message") String message) {
    }
}
