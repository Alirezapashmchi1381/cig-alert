# Architecture: MVC
- models/: data and business logic only, no HTTP or UI code
- views/: templates/components only, no DB access
- controllers/: receive requests, call models, pick a view
- routes/: map URLs to controllers
- New feature = one model + one controller + its views + tests
- Never call a model directly from a view