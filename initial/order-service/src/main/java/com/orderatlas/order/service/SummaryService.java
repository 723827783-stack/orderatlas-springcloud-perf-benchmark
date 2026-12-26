package com.orderatlas.order.service;

import com.orderatlas.order.client.CatalogClient;
import com.orderatlas.order.client.dto.CatalogCategory;
import com.orderatlas.order.client.dto.CatalogProduct;
import com.orderatlas.order.client.dto.CatalogProductPage;
import com.orderatlas.order.domain.OrderEntity;
import com.orderatlas.order.domain.OrderItemEntity;
import com.orderatlas.order.dto.CategorySummary;
import com.orderatlas.order.dto.StatusSummary;
import com.orderatlas.order.dto.SummaryResponse;
import com.orderatlas.order.dto.WarehouseSummary;
import com.orderatlas.order.repo.OrderItemRepository;
import com.orderatlas.order.repo.OrderRepository;
import com.orderatlas.order.web.ApiException;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * Dashboard aggregate over a date range (UTC calendar days, both ends inclusive).
 */
@Service
public class SummaryService {

    public static final int MAX_RANGE_DAYS = 7;

    private static final List<String> STATUS_ORDER =
            List.of("PENDING", "PICKING", "SHIPPED", "DELIVERED", "CANCELLED");
    private static final String[] WAREHOUSE_NAMES = {"WH-EAST", "WH-NORTH", "WH-SOUTH", "WH-WEST"};
    private static final int CATALOG_PAGE_SIZE = 100;

    private final OrderRepository orderRepository;
    private final OrderItemRepository orderItemRepository;
    private final CatalogClient catalogClient;

    public SummaryService(OrderRepository orderRepository,
                          OrderItemRepository orderItemRepository,
                          CatalogClient catalogClient) {
        this.orderRepository = orderRepository;
        this.orderItemRepository = orderItemRepository;
        this.catalogClient = catalogClient;
    }

    public SummaryResponse summary(String fromRaw, String toRaw) {
        LocalDate from = parseDate(fromRaw);
        LocalDate to = parseDate(toRaw);
        if (from.isAfter(to)) {
            throw new ApiException(400, "invalid date range");
        }
        if (ChronoUnit.DAYS.between(from, to) + 1 > MAX_RANGE_DAYS) {
            throw new ApiException(400, "date range too large");
        }

        LocalDateTime start = from.atStartOfDay();
        LocalDateTime end = to.plusDays(1).atStartOfDay();
        List<OrderEntity> orders = orderRepository.findInRange(start, end);

        Map<String, long[]> byStatus = new LinkedHashMap<>();
        for (String status : STATUS_ORDER) {
            byStatus.put(status, new long[2]);
        }
        Map<String, long[]> byWarehouse = new TreeMap<>();
        for (String warehouse : WAREHOUSE_NAMES) {
            byWarehouse.put(warehouse, new long[2]);
        }
        Map<Long, long[]> byProduct = new HashMap<>();

        long totalRevenue = 0;
        long totalUnits = 0;

        for (OrderEntity order : orders) {
            List<OrderItemEntity> items = orderItemRepository.findByOrderIdOrderByIdAsc(order.getId());
            long orderRevenue = 0;
            for (OrderItemEntity item : items) {
                orderRevenue += item.getLineTotalCents();
                totalUnits += item.getQuantity();
                long[] productAgg = byProduct.computeIfAbsent(item.getProductId(), k -> new long[2]);
                productAgg[0] += item.getQuantity();
                productAgg[1] += item.getLineTotalCents();
            }
            totalRevenue += orderRevenue;
            long[] statusAgg = byStatus.get(order.getStatus());
            statusAgg[0] += 1;
            statusAgg[1] += orderRevenue;
            long[] warehouseAgg = byWarehouse.get(order.getWarehouseCode());
            warehouseAgg[0] += 1;
            warehouseAgg[1] += orderRevenue;
        }

        // Resolve product -> category by walking the catalogue, one category at a time.
        Map<Long, String> categoryByProduct = new HashMap<>();
        List<String> categoryNames = new ArrayList<>();
        for (CatalogCategory category : catalogClient.categories().categories()) {
            categoryNames.add(category.name());
            int page = 1;
            while (true) {
                CatalogProductPage productPage =
                        catalogClient.listProducts(category.name(), "", CATALOG_PAGE_SIZE, page);
                for (CatalogProduct product : productPage.items()) {
                    categoryByProduct.put(product.id(), product.category());
                }
                if (productPage.items().isEmpty()
                        || (long) page * CATALOG_PAGE_SIZE >= productPage.total()) {
                    break;
                }
                page++;
            }
        }

        Map<String, long[]> byCategory = new LinkedHashMap<>();
        for (String name : categoryNames) {
            byCategory.put(name, new long[2]);
        }
        for (Map.Entry<Long, long[]> entry : byProduct.entrySet()) {
            String category = categoryByProduct.get(entry.getKey());
            if (category == null || !byCategory.containsKey(category)) {
                continue;
            }
            long[] agg = byCategory.get(category);
            agg[0] += entry.getValue()[0];
            agg[1] += entry.getValue()[1];
        }

        List<StatusSummary> statusList = new ArrayList<>();
        for (String status : STATUS_ORDER) {
            long[] agg = byStatus.get(status);
            statusList.add(new StatusSummary(status, agg[0], agg[1]));
        }

        List<WarehouseSummary> warehouseList = new ArrayList<>();
        for (Map.Entry<String, long[]> entry : byWarehouse.entrySet()) {
            warehouseList.add(new WarehouseSummary(entry.getKey(), entry.getValue()[0], entry.getValue()[1]));
        }
        warehouseList.sort(Comparator.comparingLong(WarehouseSummary::orderCount).reversed()
                .thenComparing(WarehouseSummary::warehouse));

        List<CategorySummary> categoryList = new ArrayList<>();
        for (Map.Entry<String, long[]> entry : byCategory.entrySet()) {
            categoryList.add(new CategorySummary(entry.getKey(), entry.getValue()[0], entry.getValue()[1]));
        }
        categoryList.sort(Comparator.comparingLong(CategorySummary::revenueCents).reversed()
                .thenComparing(CategorySummary::category));

        return new SummaryResponse(
                from.toString(), to.toString(), orders.size(), totalRevenue, totalUnits,
                statusList, warehouseList, categoryList);
    }

    private static LocalDate parseDate(String raw) {
        if (raw == null || raw.isBlank()) {
            throw new ApiException(400, "invalid date");
        }
        try {
            return LocalDate.parse(raw);
        } catch (DateTimeParseException e) {
            throw new ApiException(400, "invalid date");
        }
    }
}
