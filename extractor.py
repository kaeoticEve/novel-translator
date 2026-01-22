"""
Unified Novel Extractor using Playwright
Supports: Pixiv, Kemono
"""
import logging
import asyncio
import re
from typing import Dict, Optional, List
from urllib.parse import urlparse
from playwright.async_api import async_playwright, Page, Browser

import config

logger = logging.getLogger(__name__)

class PixivExtractor:
    """Wrapper for unified extraction interface.
    Backward compatible name, but now acts as a factory/router.
    """
    def __init__(self):
        self.browser: Optional[Browser] = None
        self.playwright = None
        
    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=config.PIXIV_CONFIG["headless"]
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def login(self):
        """
        Placeholder for login logic.
        Actual authentication is handled per-site inside extract_novel or via cookies injection.
        For Pixiv, we verify cookies if needed.
        """
        pass

    async def extract_novel(self, url: str) -> Dict:
        """
        Route to appropriate extractor based on URL.
        """
        domain = urlparse(url).netloc
        
        if "pixiv.net" in domain:
            return await self._extract_pixiv(url)
        elif "kemono" in domain:
            return await self._extract_kemono(url)
        else:
            raise ValueError(f"Unsupported domain: {domain}")

    # ==========================================
    # KEMONO EXTRACTOR
    # ==========================================
    async def _extract_kemono(self, url: str) -> Dict:
        logger.info(f"Using Kemono Extractor for: {url}")
        page = await self.browser.new_page()
        
        try:
            await page.goto(url)
            # Wait for content or Cloudflare
            await page.wait_for_load_state("domcontentloaded")
            
            # Simple check for Cloudflare challenge
            title_text = await page.title()
            if "Just a moment" in title_text:
                logger.info("Cloudflare challenge detected, waiting...")
                await page.wait_for_selector("h1.post__title", timeout=30000)

            await page.wait_for_selector(".post__content")

            # Extract Metadata
            title_el = await page.query_selector(".post__title span")
            # Fallback if span not found
            if not title_el:
                title_el = await page.query_selector(".post__title")
                
            title = await title_el.inner_text() if title_el else "Unknown Title"
            
            author_el = await page.query_selector(".post__user-name")
            author = await author_el.inner_text() if author_el else "Unknown Author"
            
            logger.info(f"Found novel: {title} by {author}")

            # Extract Content
            # Kemono content is usually raw HTML in .post__content
            # We need to parse it into paragraphs and images.
            paragraphs = await page.evaluate("""() => {
                const root = document.querySelector('.post__content');
                if (!root) return ["Error: Content not found"];
                
                const results = [];
                let currentText = "";
                
                function flush() {
                    if (currentText.trim()) {
                        results.push(currentText.trim());
                    }
                    currentText = "";
                }
                
                function isBlock(tag) {
                    return ['DIV', 'P', 'PRE', 'BR', 'HR', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'BLOCKQUOTE'].includes(tag);
                }
                
                function traverse(node) {
                    if (node.nodeType === Node.TEXT_NODE) {
                        currentText += node.textContent;
                    } else if (node.nodeType === Node.ELEMENT_NODE) {
                        const tag = node.tagName;
                        
                        if (tag === 'IMG') {
                            flush();
                            const src = node.getAttribute('src') || node.getAttribute('data-src');
                            if (src) results.push(`[IMAGE: ${src}]`);
                        } else if (tag === 'BR') {
                            flush(); // Treat BR as paragraph break
                        } else {
                            const isBlockElement = isBlock(tag);
                            
                            if (isBlockElement) flush();
                            
                            // Traverse children
                            Array.from(node.childNodes).forEach(child => traverse(child));
                            
                            if (isBlockElement) flush();
                        }
                    }
                }
                
                traverse(root);
                flush();
                
                // Post-processing: Remove duplicates or empty
                return results.filter(p => p.length > 0);
            }""")
            
            logger.info(f"Extracted {len(paragraphs)} paragraphs.")
            
            return {
                "title": title.strip(),
                "author": author.strip(),
                "url": url,
                "paragraphs": paragraphs,
                "total_paragraphs": len(paragraphs)
            }

        except Exception as e:
            logger.error(f"Kemono extraction failed: {e}")
            raise
        finally:
            await page.close()

    # ==========================================
    # PIXIV EXTRACTOR (Legacy Logic)
    # ==========================================
    async def _extract_pixiv(self, url: str) -> Dict:
        logger.info(f"Using Pixiv Extractor for: {url}")
        
        # Cookie Injection Logic
        if config.PIXIV_CONFIG.get("cookies"):
            cookies = config.PIXIV_CONFIG["cookies"]
            if cookies[0]["value"] != "YOUR_PHPSESSID_HERE":
                context = await self.browser.new_context()
                await context.add_cookies(cookies)
                page = await context.new_page()
            else:
                page = await self.browser.new_page()
        else:
            page = await self.browser.new_page()
        
        try:
            await page.goto(url)
            await page.wait_for_load_state("networkidle")
            
            # Handle R-18 warning
            # Selectors might need updating based on Pixiv's current UI
            try:
                # Try multiple common selectors for the "Yes, I am 18" button
                confirm_selectors = [
                    "text='Yes, I am over 18'",
                    "button:has-text('Yes')", 
                    ".r18-modal-confirm" 
                ]
                for sel in confirm_selectors:
                    if await page.query_selector(sel):
                        await page.click(sel)
                        await page.wait_for_load_state("networkidle")
                        break
            except:
                pass # Continue if not found

            # Extract Metadata
            title_el = await page.query_selector("h1")
            title = await title_el.inner_text() if title_el else "Unknown Title"
            
            author_el = await page.query_selector("a[href*='/users/']")
            author = await author_el.inner_text() if author_el else "Unknown Author"
            
            logger.info(f"Found novel: {title} by {author}")
            
            # Extract Content
            # Robust extraction for Pixiv including Images
            paragraphs = await page.evaluate("""() => {
                const results = [];
                
                // Try specific novel viewer containers
                // .novel-view is common, or generic sc- classes
                // We search for the main container
                const possibleContainers = [
                    document.querySelector('.novel-view'),
                    document.querySelector('#novel-text'),
                    document.querySelector('main section'), // Generic fallback
                    // document.body // REMOVED: Too broad, causes icon capture
                ];
                
                // Better fallback: find container with many <p> tags
                let content = possibleContainers.find(c => c && c.querySelectorAll('p').length > 5);
                
                // Last resort fallback strategy
                if (!content) {
                     const allDivs = document.querySelectorAll('div');
                     for (const div of allDivs) {
                         if (div.querySelectorAll('p').length > 10) {
                             content = div;
                             break;
                         }
                     }
                }
                
                if (!content) return ["Error: Could not locate novel text."];
                
                // Get all relevant children (P for text, FIGURE/IMG for images)
                // Pixiv uses <p> for text. Images might be directly <img> or inside <figure>
                // We iterate over all elements to preserve order
                
                const elements = content.querySelectorAll('p, figure, img');
                
                elements.forEach(el => {
                    if (el.tagName === 'P') {
                        const t = el.innerText.trim();
                        // Filter out UI text like "123 likes" if it slipped in
                        if (t && t.length > 0) results.push(t);
                    } else if (el.tagName === 'IMG' || (el.tagName === 'FIGURE' && el.querySelector('img'))) {
                        const img = el.tagName === 'IMG' ? el : el.querySelector('img');
                        if (!img) return;
                        
                        const src = img.getAttribute('data-src') || img.getAttribute('src');
                        if (!src) return;
                        
                        // --- FILTERING LOGIC ---
                        // 1. Ignore known UI assets
                        if (src.includes('/static/media/') || src.endsWith('.svg') || src.includes('avatar')) return;
                        
                        // 2. Ignore small icons (if dimensions are known)
                        const w = parseInt(img.getAttribute('width'));
                        const h = parseInt(img.getAttribute('height'));
                        if (w && w < 100 && h && h < 100) return;
                        
                        // 3. Ignore if class indicates icon
                        if (img.className.includes('icon') || img.className.includes('avatar')) return;
                        
                        results.push(`[IMAGE: ${src}]`);
                    }
                });
                
                return results;
            }""")
            
            # Filter out UI noise if we grabbed global p tags
            # (Simple heuristic: exclude very short navigation-like texts if needed)
            paragraphs = [p for p in paragraphs if len(p) > 1 or p in ["「", "」", "…"]]

            logger.info(f"Extracted {len(paragraphs)} paragraphs.")
            
            return {
                "title": title,
                "author": author,
                "url": url,
                "paragraphs": paragraphs,
                "total_paragraphs": len(paragraphs)
            }
            
        except Exception as e:
            logger.error(f"Pixiv extraction failed: {e}")
            raise
        finally:
            await page.close()

if __name__ == "__main__":
    pass
