"""
Authentication System for Mobile Access
Handles token generation, validation, and QR code creation.
"""
import secrets
import time
import io
import base64
import logging
from typing import Dict, Optional
import qrcode
import qrcode.constants

import config

logger = logging.getLogger(__name__)

class AuthManager:
    def __init__(self):
        # Maps token -> session_data
        self.sessions: Dict[str, Dict] = {}
        
    def create_session(self, ip_address: str) -> str:
        """
        Create a new session token.
        Limits total sessions for security.
        """
        # Cleanup expired sessions
        self._cleanup()
        
        if len(self.sessions) >= config.MAX_SESSIONS:
            # Remove oldest session
            sorted_sessions = sorted(self.sessions.items(), key=lambda x: x[1]['created_at'])
            if sorted_sessions:
                del self.sessions[sorted_sessions[0][0]]
        
        token = secrets.token_urlsafe(32)
        self.sessions[token] = {
            "created_at": time.time(),
            "ip_address": ip_address,
            "last_active": time.time()
        }
        logger.info(f"Created session for {ip_address}")
        return token

    def validate_token(self, token: str) -> bool:
        """Check if token is valid and not expired."""
        if not token or token not in self.sessions:
            return False
            
        session = self.sessions[token]
        if time.time() - session["created_at"] > config.AUTH_TOKEN_EXPIRY:
            del self.sessions[token]
            return False
            
        session["last_active"] = time.time()
        return True

    def generate_qr_code(self, url: str) -> str:
        """
        Generate a QR code for the given URL.
        Returns base64 encoded image string.
        """
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode()
        return f"data:image/png;base64,{img_str}"

    def _cleanup(self):
        """Remove expired sessions."""
        now = time.time()
        expired = [
            token for token, data in self.sessions.items() 
            if now - data["created_at"] > config.AUTH_TOKEN_EXPIRY
        ]
        for token in expired:
            del self.sessions[token]

# Singleton
_auth_manager = None

def get_auth_manager():
    global _auth_manager
    if _auth_manager is None:
        _auth_manager = AuthManager()
    return _auth_manager
