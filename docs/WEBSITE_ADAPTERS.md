# Website Adapters

- `EcommerceAdapterA` (`backend/app/websites/adapter_a.py`): Table/class-based selectors (`.product-row`, `.seller-box`, `.contact-strip`) with heading fallback.
- `EcommerceAdapterB` (`backend/app/websites/adapter_b.py`): Semantic data-attribute selectors (`data-sku`, `data-role`, `data-field`) with heading fallback.
- Both implement `WebsiteAdapter` (`backend/app/websites/base.py`) and never invent missing values (returning `"unresolved"` when absent).
