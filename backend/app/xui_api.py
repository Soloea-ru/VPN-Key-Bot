import httpx
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from app.config import Config

class XUIApi:
    def __init__(self):
        self.base_url = Config.XUI_URL
        self.api_token = Config.XUI_API_TOKEN
        self.username = Config.XUI_USERNAME
        self.password = Config.XUI_PASSWORD

        self.session = httpx.AsyncClient(timeout=30.0)

def _get_headers(self) -> Dict[str, str]:
    headers={
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    if self.api_token:
        headers["Authorization"] = f"Bearer {self.api_token}"
    return headers

# ****ВХОД ЧЕРЕЗ ЛОГИН****      
# async def login(self) -> bool:
#     try:
#         responce = await.self.session.post(
#             f"{self.base_url}/login",
#             data = {
#                 "username": self.username,
#                 "password": self.password
#             }
#         )
#         if responce.status_code == 200:
#             self.cookies = responce.cookies
#             print(f"Успешный вход в 3X-UI панель: {self.base_url}")
#             return True
#         else:
#             print(f"Ошибка входа: статус {responce.status_code}")
#             return False
#     except Exception as e:
#         print(f"Ошибка подключения к 3X-UI: {e}")
#         return False
    
async def get_inbounds(self) -> List[Dict]:
    try: 
        responce = await self.session.get(
            f"{self.base_url}/panel/api/inbounds/list",
            headers=self._get_headers()
        )

        if responce.status_code == 200:
            data = responce.json()
            if data.get('success'):
                return data.get('obj', [])
            else:
                print(f"API ошибка: {data.get('msg')}")
                return[]
        else:
            print(f"HTTP ошибка: {responce.status_code}")
            return []
    
    except Exception as e:
        print(f"Ошибка получения инбаундов: {e}")
        return []
    
async def get_inbound_by_id(self, inbound_id: int) -> Optional[Dict]:
    try:
        responce = await self.session.get(
            f"{self.base_url}/panel/api/inbounds/get/{inbound_id}",
            headers=self._get_headers()
        )

        if responce.status_code == 200:
            data = responce.json()
            if data.get('success'):
                return data.get('obj')
        return None
    
    except Exception as e:
        print(f"Ошибка получения инбаунда: {e}")
        return None
    
async def create_client(self, port: int, email: str, traffic_limit_gb: int, expiry_days: int) -> Optional[Dict]:
    try: 
        client_uuid = str(uuid.uuid4())
        expiry_time = int((datetime.now() + timedelta(days=expiry_days)).timestamp()*1000)
        traffic_bytes = traffic_limit_gb * 53687091200

        client_config = {
            "id": client_uuid,
            "flow": "xtls-rprx-vision",
            "email": email,
            "limitIp": 2,
            "totalGB": traffic_bytes,
            "expiryTime": expiry_time,
            "enable": True,
            "tgId": "",
            "subId": ""
        }

        inbounds = await self.get_inbounds()

        existing_inbound = None
        for inbound in inbounds:
            if inbound.get('port') == port:
                existing_inbound = inbound
                break

        if existing_inbound:
            inbound_id = existing_inbound.get('id')

            import json
            current_settings = json.loads(existing_inbound.get('settings', '{}'))
            current_clients = current_settings.get('clients', [])

            current_clients.append(client_config)
            current_settings['clients'] = current_clients

            update_payload = {
                "id": inbound_id,
                "remark": existing_inbound.get('remark', f"VPN Port {port}"),
                "port": port,
                "protocol": existing_inbound.get('protocol', 'vless'),
                "settings": json.dumps(current_settings),
                "streamSettings": existing_inbound.get('streamSettings'),
                "sniffing": existing_inbound.get('sniffing'),
                "enable": existing_inbound.get('enable', True),
                "expiryTime": existing_inbound.get('expiryTime', 0),
                "total": existing_inbound.get('total', 0),
                "listen": existing_inbound.get('listen', '')
                }
            responce = await self.session.post(
                f"{self.base_url}/panel/api/inbounds/update/{inbound_id}",
                json=update_payload,
                headers=self._get_headers()
            )
            
        else:
            # Создание нового инбауда
            import json

            settings = {
                "clients": [client_config],
                "decryption": "none",
                "fallbacks": []
            }

            stream_settings = {
                "network": "tcp",
                "security": "reality",
                "realitySettings": {
                    "show": False,
                    "dest": "www.amazon.com:443",
                    "xver": 0,
                    "serverNames": ["www.amazon.com"],
                    "privateKey": "",
                    "shortIds": ["6ba85179e30d4fc2"],
                    "settings": {
                        "publicKey": "",
                        "fingerprint": "chrome",
                        "serverName": "",
                        "spiderX": "/"
                    }
                }
            }

            sniffing = {
                "enabled": True,
                "destOverride": ["http", "tls"]
            }

            inbound_payload = {
                "enable": True,
                "remark": f"VPN USER {email}",
                "listen": "",
                "port": port,
                "protocol": "vless",
                "expiryTime": 0,
                "total": 0,
                "settings": json.dumps(settings),
                "streamSettings": json.dumps(stream_settings),
                "sniffing": json.dumps(sniffing)
            }

            responce = await self.session.post(
                f"{self.base_url}/panel/api/inbouds/add",
                json=inbound_payload,
                headers=self._get_headers()
            )

        if responce.status_code == 200:
            result = responce.json()
            if result.get('success'):
                print(f"Клиент {email} создан на порту {port}")
                return {
                    "port": port,
                    "email": email,
                    "uuid": client_uuid,
                    "expiry_time": expiry_time
                }
            else:
                print(f"API ошибка: {result.get('msg')}")
                return None
        
        else: 
            print(f"HTTP Error: {responce.status_code}")
            return None
        
    except Exception as e:
        print(f"Error create client: {e}")
        return None
    
async def delete_client_by_email(self, inbound_id: int, email: str) -> bool:
    try:
        responce = await self.session.post(
            f"{self.base_url}/panel/api/inbounds/{inbound_id}/delClientByEmail/{email}",
            headers=self._get_headers()
        )
        
        if responce.status_code == 200:
            result = responce.json()
            return result.get('success', False)
        return False
    
    except Exception as e:
        print(f"Error deleted client: {e}")
        return False
    
async def get_client_link(self, inbound_id: int, email: str) -> Optional[List[str]]:
    try:
        responce = await self.session.get(
            f"{self.base_url}/panel/api/inbounds/getClientLinks/{inbound_id}/{email}",
            headers=self._get_headers()
        )

        if responce.status_code == 200:
            result = responce.json()
            if result.get('success'):
                return result.get('obj', [])
        return None
    
    except Exception as e:
        print(f"Error getting link: {e}")

async def get_traffic_client(self, email: str) -> Optional[Dict]:
    try:
        responce = await self.session.get(
            f"{self.base_url}/panel/api/imbounds/getClientTraffics/{email}",
            headers=self._get_headers()
        )

        if responce.status_code == 200:
            result = responce.json()
            if result.get('success'):
                return result.get('obj')
            return None
    
    except Exception as e:
        print(f"Error getting traffic: {e}")
        return None
    