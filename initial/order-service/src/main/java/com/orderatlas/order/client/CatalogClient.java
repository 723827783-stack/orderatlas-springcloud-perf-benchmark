package com.orderatlas.order.client;

import com.orderatlas.order.client.dto.CatalogCategories;
import com.orderatlas.order.client.dto.CatalogProduct;
import com.orderatlas.order.client.dto.CatalogProductPage;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestParam;

/**
 * OpenFeign client for the catalog service.  The target host comes from the
 * static ("simple") Spring Cloud discovery client configured in application.yml.
 */
@FeignClient(name = "catalog-service")
public interface CatalogClient {

    @GetMapping("/api/catalog/products/{id}")
    CatalogProduct getProduct(@PathVariable("id") long id);

    @GetMapping("/api/catalog/products")
    CatalogProductPage listProducts(@RequestParam("category") String category,
                                    @RequestParam("q") String q,
                                    @RequestParam("limit") int limit,
                                    @RequestParam("page") int page);

    @GetMapping("/api/catalog/categories")
    CatalogCategories categories();
}
