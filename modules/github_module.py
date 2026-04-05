import requests
from typing import Optional
from core.models import Person, SearchResultItem
from modules.base import BaseSearchModule

class GitHubModule(BaseSearchModule):
    def search(self, name: str, city: Optional[str] = None) -> Person:
        person = Person(name=name)
        query = f'q="{name}"+type:user'
        if city:
            query += f'+location:"{city}"'
        
        url = f"https://api.github.com/search/users?{query}"
        
        try:
            response = requests.get(url, headers={"Accept": "application/vnd.github.v3+json"})
            if response.status_code == 200:
                data = response.json()
                items = data.get("items", [])
                
                for item in items[:3]:  # Take up to top 3 results
                    github_url = item.get("html_url")
                    person.links.append(github_url)
                    
                    # Fetch detailed user info
                    user_resp = requests.get(item.get("url"), headers={"Accept": "application/vnd.github.v3+json"})
                    if user_resp.status_code == 200:
                        user_data = user_resp.json()
                        company = user_data.get("company")
                        if company:
                            person.workplaces.append(company)
                            
                        # Add a finding item
                        person.findings.append(SearchResultItem(
                            source="GitHub",
                            url=github_url,
                            title=f"GitHub Profile: {user_data.get('login')}",
                            snippet=cast_str(user_data.get("bio"))
                        ))
        except Exception as e:
            # Simply carry on in case of failure
            pass
            
        return person

def cast_str(val):
    if val is None:
        return ""
    return str(val)
