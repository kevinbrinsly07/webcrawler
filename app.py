from flask import Flask, render_template, request, send_file, flash, redirect, url_for
import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import uuid
import os
import urllib.robotparser
from urllib.parse import urlparse, urljoin
import re

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'  # Change this in production

def is_valid_url(url):
    """Validate if URL starts with http or https"""
    return url.startswith(('http://', 'https://'))

def get_domain(url):
    """Extract domain from URL"""
    parsed = urlparse(url)
    return parsed.netloc

def check_robots_txt(url):
    """Check if crawling is allowed by robots.txt"""
    try:
        rp = urllib.robotparser.RobotFileParser()
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp.set_url(robots_url)
        rp.read()
        return rp.can_fetch('*', url)
    except:
        return True  # If can't read robots.txt, assume allowed

def extract_page_data(url, soup):
    """Extract data from a page"""
    title = soup.title.string if soup.title else 'No Title'
    
    # Extract main text from <p> tags
    paragraphs = soup.find_all('p')
    text_content = ' '.join([p.get_text() for p in paragraphs])
    text_content = text_content[:1000] + '...' if len(text_content) > 1000 else text_content
    
    # Extract outgoing links (same domain)
    domain = get_domain(url)
    links = []
    for a in soup.find_all('a', href=True):
        href = urljoin(url, a['href'])
        if urlparse(href).netloc == domain and href not in links:
            links.append(href)
    links = links[:20]  # Limit to 20 links
    
    return {
        'url': url,
        'title': title,
        'text_content': text_content,
        'outgoing_links': ', '.join(links),
    }

def crawl_website(start_url, max_pages=20, max_depth=3):
    """Crawl the website and collect data"""
    if not check_robots_txt(start_url):
        raise ValueError("Crawling not allowed by robots.txt")
    
    domain = get_domain(start_url)
    visited = set()
    to_visit = [(start_url, 0)]  # (url, depth)
    data = []
    
    headers = {
        'User-Agent': 'WebCrawlerExcelExporter/1.0 (Educational Purpose; Contact: your-email@example.com)'
    }
    
    while to_visit and len(data) < max_pages:
        current_url, depth = to_visit.pop(0)
        
        if current_url in visited or depth > max_depth:
            continue
        
        visited.add(current_url)
        
        try:
            response = requests.get(current_url, headers=headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            page_data = extract_page_data(current_url, soup)
            page_data['depth'] = depth
            data.append(page_data)
            
            # Find new links to visit
            if depth < max_depth:
                for a in soup.find_all('a', href=True):
                    href = urljoin(current_url, a['href'])
                    if (urlparse(href).netloc == domain and 
                        href not in visited and 
                        (href, depth + 1) not in to_visit):
                        to_visit.append((href, depth + 1))
            
            # Polite delay
            time.sleep(1.5)
            
        except Exception as e:
            print(f"Error crawling {current_url}: {e}")
            continue
    
    return data

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        url = request.form.get('url')
        max_pages = min(int(request.form.get('max_pages', 20)), 50)  # Cap at 50
        max_depth = int(request.form.get('max_depth', 3))
        
        if not is_valid_url(url):
            flash('Invalid URL. Must start with http:// or https://', 'error')
            return redirect(url_for('index'))
        
        try:
            # Crawl the website
            crawled_data = crawl_website(url, max_pages, max_depth)
            
            if not crawled_data:
                flash('No data could be crawled. Please check the URL and try again.', 'error')
                return redirect(url_for('index'))
            
            # Create DataFrame and save to Excel
            df = pd.DataFrame(crawled_data)
            filename = f"crawl_results_{uuid.uuid4().hex}.xlsx"
            filepath = os.path.join('/tmp', filename)  # Use /tmp for temporary files
            df.to_excel(filepath, index=False)
            
            # Send file for download
            return send_file(filepath, as_attachment=True, download_name='crawl_results.xlsx')
            
        except ValueError as e:
            flash(str(e), 'error')
            return redirect(url_for('index'))
        except Exception as e:
            flash('An error occurred during crawling. Please try again.', 'error')
            return redirect(url_for('index'))
    
    return render_template('index.html')

if __name__ == '__main__':
    app.run(debug=True)