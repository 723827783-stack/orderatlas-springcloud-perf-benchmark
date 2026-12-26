package com.orderatlas.order.web;

import com.orderatlas.order.dto.OrderDetailResponse;
import com.orderatlas.order.dto.OrderListResponse;
import com.orderatlas.order.dto.SummaryResponse;
import com.orderatlas.order.service.OrderQueryService;
import com.orderatlas.order.service.SummaryService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/orders")
public class OrderController {

    private final OrderQueryService orderQueryService;
    private final SummaryService summaryService;

    public OrderController(OrderQueryService orderQueryService, SummaryService summaryService) {
        this.orderQueryService = orderQueryService;
        this.summaryService = summaryService;
    }

    @GetMapping
    public OrderListResponse list(@RequestParam(required = false) String status,
                                  @RequestParam(required = false) String priority,
                                  @RequestParam(required = false) String warehouse,
                                  @RequestParam(required = false) String customerId,
                                  @RequestParam(required = false) String limit,
                                  @RequestParam(required = false) String cursor) {
        return orderQueryService.listOrders(status, priority, warehouse, customerId, limit, cursor);
    }

    @GetMapping("/summary")
    public SummaryResponse summary(@RequestParam(required = false) String from,
                                   @RequestParam(required = false) String to) {
        return summaryService.summary(from, to);
    }

    @GetMapping("/{id}")
    public OrderDetailResponse detail(@PathVariable("id") String id) {
        return orderQueryService.getOrder(id);
    }
}
