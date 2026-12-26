package com.orderatlas.catalog.web;

import com.orderatlas.catalog.dto.CategoriesResponse;
import com.orderatlas.catalog.dto.ProductPage;
import com.orderatlas.catalog.dto.ProductView;
import com.orderatlas.catalog.service.CatalogQueryService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/catalog")
public class CatalogController {

    private final CatalogQueryService catalogQueryService;

    public CatalogController(CatalogQueryService catalogQueryService) {
        this.catalogQueryService = catalogQueryService;
    }

    @GetMapping("/products")
    public ProductPage products(@RequestParam(required = false) String category,
                                @RequestParam(required = false) String q,
                                @RequestParam(required = false) String limit,
                                @RequestParam(required = false) String page) {
        return catalogQueryService.listProducts(category, q, limit, page);
    }

    @GetMapping("/products/{id}")
    public ProductView product(@PathVariable("id") String id) {
        return catalogQueryService.getProduct(id);
    }

    @GetMapping("/categories")
    public CategoriesResponse categories() {
        return catalogQueryService.categories();
    }
}
