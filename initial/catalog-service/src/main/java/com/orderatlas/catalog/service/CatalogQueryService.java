package com.orderatlas.catalog.service;

import com.orderatlas.catalog.domain.Product;
import com.orderatlas.catalog.dto.CategoriesResponse;
import com.orderatlas.catalog.dto.CategoryCount;
import com.orderatlas.catalog.dto.ProductPage;
import com.orderatlas.catalog.dto.ProductView;
import com.orderatlas.catalog.repo.ProductRepository;
import com.orderatlas.catalog.web.ApiException;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/**
 * Read side of the product master.
 */
@Service
public class CatalogQueryService {

    private static final int DEFAULT_LIMIT = 20;
    private static final int MAX_LIMIT = 100;

    private final ProductRepository productRepository;

    public CatalogQueryService(ProductRepository productRepository) {
        this.productRepository = productRepository;
    }

    public ProductView getProduct(String idRaw) {
        long id = parseId(idRaw);
        Product product = productRepository.findById(id)
                .orElseThrow(() -> new ApiException(404, "product not found"));
        return ProductView.from(product);
    }

    public ProductPage listProducts(String categoryRaw, String q, String limitRaw, String pageRaw) {
        int limit = parseLimit(limitRaw);
        int page = parsePage(pageRaw);

        String category = (categoryRaw == null || categoryRaw.isBlank()) ? null : categoryRaw;
        String needle = (q == null || q.isBlank()) ? null : q.trim().toLowerCase(Locale.ROOT);

        List<Product> all = productRepository.findAll();

        if (category != null) {
            boolean known = false;
            for (Product p : all) {
                if (p.getCategory().equals(category)) {
                    known = true;
                    break;
                }
            }
            if (!known) {
                throw new ApiException(400, "unknown category");
            }
        }

        List<Product> filtered = new ArrayList<>();
        for (Product p : all) {
            if (category != null && !p.getCategory().equals(category)) {
                continue;
            }
            if (needle != null
                    && !p.getName().toLowerCase(Locale.ROOT).contains(needle)
                    && !p.getSku().toLowerCase(Locale.ROOT).contains(needle)) {
                continue;
            }
            filtered.add(p);
        }
        filtered.sort(Comparator.comparingLong(Product::getId));

        long total = filtered.size();
        long from = (long) (page - 1) * limit;
        List<ProductView> items;
        if (from >= total) {
            items = List.of();
        } else {
            int to = (int) Math.min(total, from + limit);
            items = filtered.subList((int) from, to).stream().map(ProductView::from).toList();
        }
        return new ProductPage(items, total, page, limit);
    }

    public CategoriesResponse categories() {
        List<Product> all = productRepository.findAll();
        Map<String, Long> counts = new TreeMap<>();
        for (Product p : all) {
            counts.merge(p.getCategory(), 1L, Long::sum);
        }
        List<CategoryCount> categories = new ArrayList<>();
        for (Map.Entry<String, Long> e : counts.entrySet()) {
            categories.add(new CategoryCount(e.getKey(), e.getValue()));
        }
        return new CategoriesResponse(categories);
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

    private static int parsePage(String raw) {
        if (raw == null) {
            return 1;
        }
        int value;
        try {
            value = Integer.parseInt(raw);
        } catch (NumberFormatException e) {
            throw new ApiException(400, "invalid page");
        }
        if (value < 1) {
            throw new ApiException(400, "invalid page");
        }
        return value;
    }

    private static long parseId(String raw) {
        long value;
        try {
            value = Long.parseLong(raw);
        } catch (NumberFormatException e) {
            throw new ApiException(400, "invalid product id");
        }
        if (value <= 0) {
            throw new ApiException(400, "invalid product id");
        }
        return value;
    }
}
