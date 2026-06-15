import urllib.parse
import re
import requests
import json

try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False

def search_duckduckgo(query: str, limit: int = 5) -> list:
    """
    Performs a zero-dependency web search on DuckDuckGo HTML interface.
    Extracts result titles, URLs, and snippets.
    """
    encoded_query = urllib.parse.quote_plus(query)
    url = f"https://html.duckduckgo.com/html/?q={encoded_query}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        html = response.text
        
        # Simple, robust regex extraction of search result links and snippets
        # Results are usually structured as:
        # <a class="result__snippet" href="...">Snippet text</a>
        # <a class="result__url" href="...">URL text</a>
        # Let's search for result blocks using string partition or regex
        results = []
        
        # Extract title and URL blocks
        # <a class="result__a" href="URL">TITLE</a>
        matches = re.findall(r'<a class="result__a" href="([^"]+)">([^<]+)</a>', html)
        
        # Extract snippets
        # <a class="result__snippet" ...>SNIPPET</a>
        snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
        
        for idx, (link, title) in enumerate(matches[:limit]):
            # Clean snippet html
            snippet = ""
            if idx < len(snippets):
                snippet = re.sub(r'<[^>]+>', '', snippets[idx]).strip()
                
            # Decode outgoing DuckDuckGo redirection link if necessary
            # e.g., //duckduckgo.com/l/?uddg=HTTP_URL
            if "uddg=" in link:
                parsed_link = urllib.parse.urlparse(link)
                query_params = urllib.parse.parse_qs(parsed_link.query)
                if "uddg" in query_params:
                    link = query_params["uddg"][0]
                    
            results.append({
                "title": title.strip(),
                "url": link,
                "snippet": snippet
            })
            
        return results
    except Exception as e:
        print(f"[BrowserAgent] Web search error: {e}")
        return []

def browse_and_extract(url: str, screenshot_path: str = None) -> dict:
    """
    Navigates to a URL. If Playwright is available, runs a headless browser,
    takes a screenshot, and extracts page text. Otherwise, falls back to requests.
    """
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url

    result = {"url": url, "text": "", "screenshot": False, "method": "http"}
    
    if HAS_PLAYWRIGHT:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.set_default_timeout(15000)
                
                # Navigate
                page.goto(url)
                page.wait_for_load_state("domcontentloaded")
                
                # Extract text
                result["text"] = page.locator("body").inner_text()[:3000] # Limit size
                result["method"] = "playwright"
                
                if screenshot_path:
                    page.screenshot(path=screenshot_path)
                    result["screenshot"] = True
                    
                browser.close()
                return result
        except Exception as e:
            print(f"[BrowserAgent] Playwright browse error, falling back to HTTP: {e}")
            
    # Fallback to requests + regex strip
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()
        raw_html = res.text
        
        # Clean script/style tags and grab text
        cleaned_html = re.sub(r'<script.*?</script>', '', raw_html, flags=re.DOTALL)
        cleaned_html = re.sub(r'<style.*?</style>', '', cleaned_html, flags=re.DOTALL)
        text = re.sub(r'<[^>]+>', ' ', cleaned_html)
        text = " ".join(text.split())[:3000]
        
        result["text"] = text
        result["error"] = "Playwright not active. Installed requests fallback (no screenshots)."
    except Exception as e:
        result["error"] = f"Failed to retrieve page content: {str(e)}"
        
    return result
