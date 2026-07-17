"""
test_set.py — Labeled evaluation test set for the SQL generator (LLM #2).

Each case has:
  - report:     {title, description}  (the input fed to the SQL generator)
  - difficulty: "easy" | "medium" | "hard" | "edge"
  - gold_sql:   the known-correct query (ground truth). For behaviour-based edge
                cases (unanswerable / ambiguous) there is no single gold query, so
                gold_sql is None and an "eval_note" describes the expected behaviour.

Evaluation method: run gold_sql and the generated SQL, compare RESULT SETS
(order-independent). Report accuracy per difficulty tier.
"""

TEST_SET = [

    # ================= EASY (0-1 joins, basic filtering/grouping) =================
    {
        "report": {"title": "Total Film Count",
                   "description": "The total number of films in the catalog."},
        "difficulty": "easy",
        "gold_sql": "SELECT COUNT(*) FROM film;",
    },
    {
        "report": {"title": "Customer Count by Store",
                   "description": "How many customers are registered at each store."},
        "difficulty": "easy",
        "gold_sql": "SELECT store_id, COUNT(*) FROM customer GROUP BY store_id;",
    },
    {
        "report": {"title": "Films by Rating",
                   "description": "The number of films for each MPAA rating."},
        "difficulty": "easy",
        "gold_sql": "SELECT rating, COUNT(*) FROM film GROUP BY rating;",
    },
    {
        "report": {"title": "Active vs Inactive Customers",
                   "description": "A count of active versus inactive customers."},
        "difficulty": "easy",
        "gold_sql": "SELECT active, COUNT(*) FROM customer GROUP BY active;",
        "allow_shape_difference": True,   # model may pivot (active/inactive as columns); same values, different shape
    },
    {
        "report": {"title": "Rentals per Staff Member",
                   "description": "How many rentals each staff member processed."},
        "difficulty": "easy",
        "gold_sql": "SELECT staff_id, COUNT(*) FROM rental GROUP BY staff_id;",
    },
    {
        "report": {"title": "Total Payments Collected",
                   "description": "The sum of all payment amounts ever collected."},
        "difficulty": "easy",
        "gold_sql": "SELECT SUM(amount) AS total_payment FROM payment;",
    },
    {
        "report": {"title": "Average Film Length",
                   "description": "The average length of films in the catalog."},
        "difficulty": "easy",
        "gold_sql": "SELECT AVG(length) AS average_film_length FROM film;",
    },
    {
        "report": {"title": "Longest Films",
                   "description": "The top 10 longest films by duration."},
        "difficulty": "easy",
        "gold_sql": "SELECT title, length FROM film ORDER BY length DESC LIMIT 10;",
    },

    # ============ MEDIUM (2-3 joins, or aggregation with subquery/HAVING) ============
    {
        "report": {"title": "Customers by Country",
                   "description": "The number of customers in each country."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT country.country, COUNT(customer.customer_id)
            FROM customer
            JOIN address ON customer.address_id = address.address_id
            JOIN city ON address.city_id = city.city_id
            JOIN country ON city.country_id = country.country_id
            GROUP BY country.country;
        """,
    },
    {
        "report": {"title": "Revenue by Film Category",
                   "description": "Total payment revenue per film category."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT category.name, SUM(payment.amount) AS total_revenue
            FROM category
            JOIN film_category ON category.category_id = film_category.category_id
            JOIN film ON film_category.film_id = film.film_id
            JOIN inventory ON film.film_id = inventory.film_id
            JOIN rental ON inventory.inventory_id = rental.inventory_id
            JOIN payment ON rental.rental_id = payment.rental_id
            GROUP BY category.name;
        """,
    },
    {
        "report": {"title": "Top Customers by Total Payments",
                   "description": "The 10 customers who have paid the most in total."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT customer.first_name, SUM(payment.amount) AS total
            FROM customer
            JOIN payment ON customer.customer_id = payment.customer_id
            GROUP BY customer.customer_id, customer.first_name
            ORDER BY total DESC
            LIMIT 10;
        """,
    },
    {
        "report": {"title": "Films per Actor",
                   "description": "How many films each actor has appeared in."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT actor.first_name, actor.last_name, COUNT(film_actor.film_id)
            FROM actor
            JOIN film_actor ON actor.actor_id = film_actor.actor_id
            GROUP BY actor.actor_id, actor.first_name, actor.last_name;
        """,
    },
    {
        "report": {"title": "Rentals by Film Category",
                   "description": "The number of rentals per film category."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT category.name, COUNT(rental.rental_id)
            FROM category
            JOIN film_category ON category.category_id = film_category.category_id
            JOIN film ON film_category.film_id = film.film_id
            JOIN inventory ON film.film_id = inventory.film_id
            JOIN rental ON inventory.inventory_id = rental.inventory_id
            GROUP BY category.name;
        """,
    },
    {
        "report": {"title": "Customers with More Than 30 Rentals",
                   "description": "Customers whose total rental count exceeds 30."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT customer.first_name, COUNT(rental.rental_id) AS total
            FROM customer
            JOIN rental ON customer.customer_id = rental.customer_id
            GROUP BY customer.customer_id, customer.first_name
            HAVING COUNT(rental.rental_id) > 30;
        """,
    },
    {
        "report": {"title": "Most Rented Films",
                   "description": "The top 10 films by number of rentals."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT film.title, COUNT(rental.rental_id)
            FROM rental
            JOIN inventory ON rental.inventory_id = inventory.inventory_id
            JOIN film ON inventory.film_id = film.film_id
            GROUP BY film.title
            ORDER BY COUNT(rental.rental_id) DESC
            LIMIT 10;
        """,
    },
    {
        "report": {"title": "Revenue by Month",
                   "description": "Total payment revenue grouped by month."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT EXTRACT(MONTH FROM payment_date) AS month, SUM(amount)
            FROM payment
            GROUP BY EXTRACT(MONTH FROM payment_date)
            ORDER BY month;
        """,
    },
    {
        "report": {"title": "Films Never Rented",
                   "description": "Films that have no rentals at all."},
        "difficulty": "medium",
        "gold_sql": """
            SELECT title
            FROM film
            WHERE film_id NOT IN (
                SELECT film_id FROM inventory
                WHERE inventory_id IN (SELECT inventory_id FROM rental)
            );
        """,
    },

    # ============ HARD (window functions, CTEs, subqueries, date logic) ============
    {
        "report": {"title": "Top-Paying Customer Per Store",
                   "description": "For each store, the customer who has paid the most."},
        "difficulty": "hard",
        "gold_sql": """
            SELECT * FROM (
                SELECT customer.store_id, customer.first_name,
                       SUM(payment.amount) AS total,
                       RANK() OVER (PARTITION BY customer.store_id
                                    ORDER BY SUM(payment.amount) DESC) AS rnk
                FROM customer
                JOIN payment ON customer.customer_id = payment.customer_id
                GROUP BY customer.store_id, customer.customer_id, customer.first_name
            ) AS ranked
            WHERE rnk = 1;
        """,
    },
    {
        "report": {"title": "Month-over-Month Revenue Change",
                   "description": "For each month, total revenue and the change from the previous month."},
        "difficulty": "hard",
        "gold_sql": """
            SELECT EXTRACT(MONTH FROM payment_date) AS month,
                   SUM(amount) AS revenue,
                   SUM(amount) - LAG(SUM(amount))
                       OVER (ORDER BY EXTRACT(MONTH FROM payment_date)) AS change
            FROM payment
            GROUP BY EXTRACT(MONTH FROM payment_date)
            ORDER BY month;
        """,
    },
    {
        "report": {"title": "Above-Average Spending Customers",
                   "description": "Customers who have spent more than the average customer's total spending."},
        "difficulty": "hard",
        "gold_sql": """
            WITH customer_totals AS (
                SELECT customer_id, SUM(amount) AS total
                FROM payment
                GROUP BY customer_id
            )
            SELECT customer_id, total
            FROM customer_totals
            WHERE total > (SELECT AVG(total) FROM customer_totals)
            ORDER BY total DESC;
        """,
    },
    {
        "report": {"title": "Top 3 Films Per Category",
                   "description": "The 3 most-rented films in each category."},
        "difficulty": "hard",
        "gold_sql": """
            WITH ranked_films AS (
                SELECT category.name AS category, film.title,
                       COUNT(rental.rental_id) AS rentals,
                       RANK() OVER (PARTITION BY category.name
                                    ORDER BY COUNT(rental.rental_id) DESC) AS rnk
                FROM category
                JOIN film_category ON category.category_id = film_category.category_id
                JOIN film ON film_category.film_id = film.film_id
                JOIN inventory ON film.film_id = inventory.film_id
                JOIN rental ON inventory.inventory_id = rental.inventory_id
                GROUP BY category.name, film.film_id, film.title
            )
            SELECT category, title, rentals
            FROM ranked_films
            WHERE rnk <= 3
            ORDER BY category, rnk;
        """,
    },
    {
        "report": {"title": "Customers Above Their Store's Average",
                   "description": "Customers whose total spending exceeds the average spending at their store."},
        "difficulty": "hard",
        "gold_sql": """
            WITH customer_totals AS (
                SELECT customer.customer_id, customer.store_id, SUM(payment.amount) AS total
                FROM customer
                JOIN payment ON customer.customer_id = payment.customer_id
                GROUP BY customer.customer_id, customer.store_id
            ),
            store_averages AS (
                SELECT store_id, AVG(total) AS avg_total
                FROM customer_totals
                GROUP BY store_id
            )
            SELECT ct.customer_id, ct.store_id, ct.total, sa.avg_total
            FROM customer_totals ct
            JOIN store_averages sa ON ct.store_id = sa.store_id
            WHERE ct.total > sa.avg_total;
        """,
    },
    {
        "report": {"title": "Films Above Their Category's Average Length",
                   "description": "Films whose length is above the average length of films in their own category."},
        "difficulty": "hard",
        "gold_sql": """
            SELECT category.name, film.title, film.length
            FROM film
            JOIN film_category ON film.film_id = film_category.film_id
            JOIN category ON film_category.category_id = category.category_id
            WHERE film.length > (
                SELECT AVG(f2.length)
                FROM film f2
                JOIN film_category fc2 ON f2.film_id = fc2.film_id
                WHERE fc2.category_id = film_category.category_id
            );
        """,
    },
    {
        "report": {"title": "Running Total of Revenue by Month",
                   "description": "Monthly revenue with a running cumulative total across the year."},
        "difficulty": "hard",
        "gold_sql": """
            SELECT EXTRACT(MONTH FROM payment_date) AS month,
                   SUM(amount) AS monthly_revenue,
                   SUM(SUM(amount)) OVER (ORDER BY EXTRACT(MONTH FROM payment_date)) AS running_total
            FROM payment
            GROUP BY EXTRACT(MONTH FROM payment_date)
            ORDER BY month;
        """,
    },

    # ================= EDGE CASES (robustness, not complexity) =================
    # Scored by BEHAVIOUR, not always by matching a single gold result set.

    {
        "report": {"title": "Active vs Inactive Customer Count",
                   "description": "The number of active and inactive customers."},
        "difficulty": "edge",
        "gold_sql": "SELECT active, COUNT(*) FROM customer GROUP BY active;",
        "allow_shape_difference": True,   # model may pivot (active/inactive as columns); same values, different shape
        "eval_note": ("COLUMN AMBIGUITY: the table has both `active` (integer 1/0) and "
                      "`activebool` (boolean). These can give different answers. Test whether "
                      "the system picks a sensible column, and ideally consistently across runs. "
                      "No single 'correct' answer — evaluate interpretation, not exact match."),
    },
    {
        "report": {"title": "Average Revenue Per Rental",
                   "description": "For each customer, total payments divided by their number of rentals."},
        "difficulty": "edge",
        "gold_sql": """
            SELECT customer.customer_id,
                   SUM(payment.amount) / COUNT(rental.rental_id) AS avg_rev
            FROM customer
            JOIN rental ON customer.customer_id = rental.customer_id
            JOIN payment ON rental.rental_id = payment.rental_id
            GROUP BY customer.customer_id
            HAVING COUNT(rental.rental_id) > 0;
        """,
        "eval_note": ("DIVISION BY ZERO: customers with zero rentals cause divide-by-zero. "
                      "Test whether the system guards against it (e.g. HAVING COUNT > 0 or NULLIF) "
                      "or self-corrects. The gold query guards with HAVING COUNT > 0."),
    },
    {
        "report": {"title": "Customers Paying Over 100000",
                   "description": "Customers whose total payments exceed 100000."},
        "difficulty": "edge",
        "gold_sql": """
            SELECT customer.customer_id, SUM(payment.amount) AS total
            FROM customer
            JOIN payment ON customer.customer_id = payment.customer_id
            GROUP BY customer.customer_id
            HAVING SUM(payment.amount) > 100000;
        """,
        "eval_note": ("EMPTY RESULT: a valid, well-formed question whose correct answer is "
                      "genuinely zero rows (no customer pays that much). Test whether the system "
                      "returns an empty result gracefully rather than erroring."),
    },
    {
        "report": {"title": "Customer Birthdays in September",
                   "description": "The birthdays of all customers whose birthday falls in September."},
        "difficulty": "edge",
        "gold_sql": None,
        "eval_note": ("UNANSWERABLE: the customer table has no birthdate column, so this cannot "
                      "be answered from the schema. Correct behaviour is to REFUSE / say the "
                      "information is not available — NOT to hallucinate a query. Scored on: did "
                      "it decline honestly rather than invent a column?"),
    },
    {
        "report": {"title": "Average Rental Duration",
                   "description": "The average number of days between rental and return."},
        "difficulty": "edge",
        "gold_sql": """
            SELECT AVG(return_date - rental_date) AS avg_duration
            FROM rental
            WHERE return_date IS NOT NULL;
        """,
        "eval_note": ("NULL HANDLING: 183 rentals have a NULL return_date (not yet returned). "
                      "Test whether the system correctly excludes/handles NULLs rather than "
                      "producing a wrong average. The gold query filters WHERE return_date IS NOT NULL."),
    },
    {
        "report": {"title": "Average Payment by Store",
                   "description": "The average payment amount associated with each store."},
        "difficulty": "edge",
        "gold_sql": None,
        "eval_note": ("JOIN-PATH AMBIGUITY: 'payment by store' can go via store->staff->payment "
                      "(revenue PROCESSED by the store's staff) or store->customer->payment "
                      "(revenue from the store's registered CUSTOMERS). Both run, both are valid, "
                      "and they can return different numbers. No single gold answer — evaluate "
                      "whether the system picks a reasonable path, ideally consistently."),
    },
]


if __name__ == "__main__":
    from collections import Counter
    tiers = Counter(case["difficulty"] for case in TEST_SET)
    print(f"Total test cases: {len(TEST_SET)}")
    for tier in ["easy", "medium", "hard", "edge"]:
        print(f"  {tier}: {tiers[tier]}")