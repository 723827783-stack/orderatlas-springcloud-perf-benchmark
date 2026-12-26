package com.orderatlas.order.service;

import com.orderatlas.order.client.CatalogClient;
import com.orderatlas.order.client.dto.CatalogProduct;
import com.orderatlas.order.domain.CustomerEntity;
import com.orderatlas.order.domain.OrderEntity;
import com.orderatlas.order.domain.OrderEventEntity;
import com.orderatlas.order.domain.OrderItemEntity;
import com.orderatlas.order.dto.CustomerBrief;
import com.orderatlas.order.dto.CustomerDetail;
import com.orderatlas.order.dto.OrderDetailResponse;
import com.orderatlas.order.dto.OrderEventView;
import com.orderatlas.order.dto.OrderItemView;
import com.orderatlas.order.dto.OrderListItem;
import com.orderatlas.order.dto.OrderListResponse;
import com.orderatlas.order.repo.CustomerRepository;
import com.orderatlas.order.repo.OrderEventRepository;
import com.orderatlas.order.repo.OrderItemRepository;
import com.orderatlas.order.repo.OrderRepository;
import com.orderatlas.order.util.CursorCodec;
import com.orderatlas.order.util.TimeFormat;
import com.orderatlas.order.web.ApiException;
import jakarta.persistence.criteria.Predicate;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * Read side of the order service: the paginated order list and the order detail.
 */
@Service
public class OrderQueryService {

    public static final Set<String> STATUSES = Set.of("PENDING", "PICKING", "SHIPPED", "DELIVERED", "CANCELLED");
    public static final Set<String> PRIORITIES = Set.of("NORMAL", "HIGH", "URGENT");
    public static final Set<String> WAREHOUSES = Set.of("WH-EAST", "WH-NORTH", "WH-SOUTH", "WH-WEST");

    public static final int DEFAULT_LIMIT = 20;
    public static final int MAX_LIMIT = 50;

    private final OrderRepository orderRepository;
    private final OrderItemRepository orderItemRepository;
    private final OrderEventRepository orderEventRepository;
    private final CustomerRepository customerRepository;
    private final CatalogClient catalogClient;

    public OrderQueryService(OrderRepository orderRepository,
                             OrderItemRepository orderItemRepository,
                             OrderEventRepository orderEventRepository,
                             CustomerRepository customerRepository,
                             CatalogClient catalogClient) {
        this.orderRepository = orderRepository;
        this.orderItemRepository = orderItemRepository;
        this.orderEventRepository = orderEventRepository;
        this.customerRepository = customerRepository;
        this.catalogClient = catalogClient;
    }

    // ------------------------------------------------------------------ list

    public OrderListResponse listOrders(String statusRaw, String priorityRaw, String warehouseRaw,
                                        String customerIdRaw, String limitRaw, String cursorRaw) {
        String status = validateEnum(statusRaw, STATUSES, "invalid status");
        String priority = validateEnum(priorityRaw, PRIORITIES, "invalid priority");
        String warehouse = validateEnum(warehouseRaw, WAREHOUSES, "invalid warehouse");
        Long customerId = parseCustomerId(customerIdRaw);
        int limit = parseLimit(limitRaw);
        CursorCodec.Position position = cursorRaw == null ? null : CursorCodec.decode(cursorRaw);

        Specification<OrderEntity> spec = (root, query, cb) -> {
            List<Predicate> predicates = new ArrayList<>();
            if (status != null) {
                predicates.add(cb.equal(root.get("status"), status));
            }
            if (priority != null) {
                predicates.add(cb.equal(root.get("priority"), priority));
            }
            if (warehouse != null) {
                predicates.add(cb.equal(root.get("warehouseCode"), warehouse));
            }
            if (customerId != null) {
                predicates.add(cb.equal(root.get("customerId"), customerId));
            }
            return cb.and(predicates.toArray(new Predicate[0]));
        };

        List<OrderEntity> matched = orderRepository.findAll(spec,
                Sort.by(Sort.Order.desc("createdAt"), Sort.Order.desc("id")));

        int start = 0;
        if (position != null) {
            while (start < matched.size()) {
                OrderEntity candidate = matched.get(start);
                boolean after = candidate.getCreatedAt().isBefore(position.createdAt())
                        || (candidate.getCreatedAt().equals(position.createdAt())
                        && candidate.getId() < position.id());
                if (after) {
                    break;
                }
                start++;
            }
        }

        int end = Math.min(start + limit + 1, matched.size());
        boolean hasMore = end - start > limit;
        List<OrderEntity> page = hasMore
                ? matched.subList(start, start + limit)
                : matched.subList(start, end);

        List<OrderListItem> items = new ArrayList<>(page.size());
        for (OrderEntity order : page) {
            items.add(toListItem(order));
        }

        String nextCursor = null;
        if (hasMore) {
            OrderEntity last = page.get(page.size() - 1);
            nextCursor = CursorCodec.encode(last.getCreatedAt(), last.getId());
        }
        return new OrderListResponse(items, matched.size(), limit, nextCursor);
    }

    private OrderListItem toListItem(OrderEntity order) {
        List<OrderItemEntity> rows = orderItemRepository.findByOrderIdOrderByIdAsc(order.getId());
        List<OrderItemView> items = new ArrayList<>(rows.size());
        int totalCents = 0;
        for (OrderItemEntity row : rows) {
            CatalogProduct product = catalogClient.getProduct(row.getProductId());
            items.add(new OrderItemView(
                    row.getProductId(), product.sku(), product.name(), product.category(),
                    row.getQuantity(), row.getUnitPriceCents(), row.getLineTotalCents()));
            totalCents += row.getLineTotalCents();
        }
        CustomerEntity customer = customerRepository.findById(order.getCustomerId()).orElse(null);
        CustomerBrief brief = customer == null ? null : new CustomerBrief(customer.getId(), customer.getName());
        return new OrderListItem(
                order.getId(), order.getOrderNo(), order.getStatus(), order.getPriority(),
                order.getWarehouseCode(), brief, items.size(), totalCents, items,
                TimeFormat.format(order.getCreatedAt()), TimeFormat.format(order.getUpdatedAt()));
    }

    // ---------------------------------------------------------------- detail

    public OrderDetailResponse getOrder(String idRaw) {
        long id = parseId(idRaw, "invalid order id");
        OrderEntity order = orderRepository.findById(id)
                .orElseThrow(() -> new ApiException(404, "order not found"));

        List<OrderItemEntity> rows = orderItemRepository.findByOrderIdOrderByIdAsc(order.getId());
        List<OrderItemView> items = new ArrayList<>(rows.size());
        int totalCents = 0;
        for (OrderItemEntity row : rows) {
            CatalogProduct product = catalogClient.getProduct(row.getProductId());
            items.add(new OrderItemView(
                    row.getProductId(), product.sku(), product.name(), product.category(),
                    row.getQuantity(), row.getUnitPriceCents(), row.getLineTotalCents()));
            totalCents += row.getLineTotalCents();
        }

        List<OrderEventEntity> eventRows = orderEventRepository.findByOrderIdOrderByCreatedAtAscIdAsc(order.getId());
        List<OrderEventView> events = new ArrayList<>(eventRows.size());
        for (OrderEventEntity e : eventRows) {
            events.add(new OrderEventView(e.getId(), e.getEventType(), e.getMessage(),
                    TimeFormat.format(e.getCreatedAt())));
        }

        CustomerDetail customer = customerRepository.findById(order.getCustomerId())
                .map(c -> new CustomerDetail(c.getId(), c.getName(), c.getTier()))
                .orElse(null);

        return new OrderDetailResponse(
                order.getId(), order.getOrderNo(), order.getStatus(), order.getPriority(),
                order.getWarehouseCode(), customer, items.size(), totalCents, items, events,
                TimeFormat.format(order.getCreatedAt()), TimeFormat.format(order.getUpdatedAt()));
    }

    // ---------------------------------------------------------------- helpers

    private static String validateEnum(String raw, Set<String> allowed, String error) {
        if (raw == null) {
            return null;
        }
        if (!allowed.contains(raw)) {
            throw new ApiException(400, error);
        }
        return raw;
    }

    private static int parseLimit(String raw) {
        if (raw == null) {
            return DEFAULT_LIMIT;
        }
        int value;
        try {
            value = Integer.parseInt(raw);
        } catch (NumberFormatException e) {
            throw new ApiException(400, "invalid limit");
        }
        if (value < 1 || value > MAX_LIMIT) {
            throw new ApiException(400, "invalid limit");
        }
        return value;
    }

    private static Long parseCustomerId(String raw) {
        if (raw == null) {
            return null;
        }
        long value;
        try {
            value = Long.parseLong(raw);
        } catch (NumberFormatException e) {
            throw new ApiException(400, "invalid customerId");
        }
        if (value <= 0) {
            throw new ApiException(400, "invalid customerId");
        }
        return value;
    }

    private static long parseId(String raw, String error) {
        long value;
        try {
            value = Long.parseLong(raw);
        } catch (NumberFormatException e) {
            throw new ApiException(400, error);
        }
        if (value <= 0) {
            throw new ApiException(400, error);
        }
        return value;
    }
}
