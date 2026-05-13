"""Validation logic for Argos events and metadata."""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Union


class ValidationError(Exception):
    """Exception raised when validation fails."""
    
    def __init__(self, message: str, errors: Optional[List[Dict[str, str]]] = None):
        super().__init__(message)
        self.errors = errors or []


def validate_rfc3339(value: str) -> bool:
    """Check if string is a valid RFC3339 datetime."""
    if not value:
        return True
    try:
        # Simplified RFC3339 check
        if value.endswith('Z'):
            value = value[:-1] + '+00:00'
        datetime.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def validate_ip(value: str) -> bool:
    """Check if string is a valid IP address."""
    if not value:
        return True
    # Simplified IP check (v4 and v6)
    ipv4_pattern = r'^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$'
    ipv6_pattern = r'^([0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}$|^(([0-9a-fA-F]{1,4}:){0,6}[0-9a-fA-F]{1,4})?::(([0-9a-fA-F]{1,4}:){0,6}[0-9a-fA-F]{1,4})?$'
    return bool(re.match(ipv4_pattern, value) or re.match(ipv6_pattern, value))


def validate_uuid(value: str) -> bool:
    """Check if string is a valid UUID."""
    if not value:
        return True
    uuid_pattern = r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
    return bool(re.match(uuid_pattern, value))


def validate_metadata(metadata: Dict[str, Any]) -> None:
    """
    Validate ingestion metadata according to standard rules.
    
    Rules:
    - externalID: required, 1-512 characters.
    - env_id: optional, valid UUID.
    - client_ip: optional, valid IP.
    - timestamp: optional, valid RFC3339.
    - userAgent: optional, max 1024 characters.
    - sessionID: optional, max 256 characters.
    """
    errors = []
    
    # externalID is required
    ext_id = metadata.get('externalID') or metadata.get('external_id')
    if not ext_id:
        errors.append({'field': 'externalID', 'message': 'cannot be empty'})
    elif len(str(ext_id)) > 512:
        errors.append({'field': 'externalID', 'message': 'exceeds maximum length'})
    
    # env_id
    env_id = metadata.get('env_id') or metadata.get('environment_id')
    if env_id and not validate_uuid(str(env_id)):
        errors.append({'field': 'env_id', 'message': 'must be a valid UUID'})
        
    # client_ip
    client_ip = metadata.get('client_ip') or metadata.get('ipAddress')
    if client_ip and not validate_ip(str(client_ip)):
        errors.append({'field': 'client_ip', 'message': 'invalid IP address format'})
        
    # timestamp
    timestamp = metadata.get('timestamp') or metadata.get('time')
    if timestamp and not validate_rfc3339(str(timestamp)):
        errors.append({'field': 'timestamp', 'message': 'must be a valid RFC3339 datetime'})
        
    # userAgent
    ua = metadata.get('userAgent') or metadata.get('user_agent')
    if ua and len(str(ua)) > 1024:
        errors.append({'field': 'userAgent', 'message': 'exceeds maximum length'})
        
    # sessionID
    sid = metadata.get('sessionID') or metadata.get('session_id')
    if sid and len(str(sid)) > 256:
        errors.append({'field': 'sessionID', 'message': 'exceeds maximum length'})
        
    if errors:
        raise ValidationError("Validation failed", errors)
