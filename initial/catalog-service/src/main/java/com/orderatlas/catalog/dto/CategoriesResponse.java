package com.orderatlas.catalog.dto;

import java.util.List;

public record CategoriesResponse(List<CategoryCount> categories) {
}
