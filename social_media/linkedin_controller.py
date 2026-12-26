from .base import PlatformController, encoded_query


class LinkedInController(PlatformController):
    platform = "linkedin"
    base_url = "https://www.linkedin.com"

    def search_url(self, query: str, category: str = "all") -> str:
        route = {"people": "people", "companies": "companies", "jobs": "jobs", "all": "all"}.get(category)
        if not route:
            raise ValueError("LinkedIn search type must be people, companies, jobs, or all.")
        return f"https://www.linkedin.com/search/results/{route}/?keywords={encoded_query(query)}"
