from typing import Optional, Dict, Any
import logging
import httpx
from msal import ConfidentialClientApplication
from fastapi import HTTPException, status

from app.core.config import settings
from app.auth.models import User, UserCreate

logger = logging.getLogger(__name__)

class AzureOAuthProvider:
    """Proveedor OAuth para Azure AD / Microsoft Entra ID."""
    
    def __init__(self):
        self.client_id = settings.AZURE_CLIENT_ID
        self.client_secret = settings.AZURE_CLIENT_SECRET
        self.tenant_id = settings.AZURE_TENANT_ID
        self.authority = f"{settings.AZURE_AUTHORITY}/{self.tenant_id}"
        
        # Configurar MSAL
        self.app = ConfidentialClientApplication(
            client_id=self.client_id,
            client_credential=self.client_secret,
            authority=self.authority
        ) if self.client_id and self.client_secret else None
        
        # Scopes requeridos
        self.scopes = ["User.Read", "email", "profile", "openid"]
        
    def get_authorization_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        """
        Obtener URL de autorización para Azure AD.
        
        Args:
            redirect_uri: URI de redirección después de la autorización
            state: Parámetro de estado para CSRF protection
            
        Returns:
            URL de autorización
        """
        if not self.app:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Azure OAuth not configured"
            )
        
        try:
            auth_url = self.app.get_authorization_request_url(
                scopes=self.scopes,
                redirect_uri=redirect_uri,
                state=state
            )
            
            logger.info(f"URL de autorización generada para redirect_uri: {redirect_uri}")
            return auth_url
            
        except Exception as e:
            logger.error(f"Error generando URL de autorización: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error generating authorization URL"
            )
    
    async def exchange_code_for_token(self, authorization_code: str, redirect_uri: str) -> Dict[str, Any]:
        """
        Intercambiar código de autorización por tokens.
        
        Args:
            authorization_code: Código de autorización de Azure AD
            redirect_uri: URI de redirección utilizada en la autorización
            
        Returns:
            Diccionario con tokens y información del usuario
        """
        if not self.app:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Azure OAuth not configured"
            )
        
        try:
            # Intercambiar código por token
            result = self.app.acquire_token_by_authorization_code(
                code=authorization_code,
                scopes=self.scopes,
                redirect_uri=redirect_uri
            )
            
            if "access_token" not in result:
                error_description = result.get("error_description", "Unknown error")
                logger.error(f"Error obteniendo token: {error_description}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Error obtaining token: {error_description}"
                )
            
            # Obtener información del usuario
            user_info = await self._get_user_info(result["access_token"])\n            \n            return {\n                "access_token": result["access_token"],\n                "refresh_token": result.get("refresh_token"),\n                "expires_in": result.get("expires_in"),\n                "user_info": user_info\n            }\n            \n        except HTTPException:\n            raise\n        except Exception as e:\n            logger.error(f"Error intercambiando código por token: {e}")\n            raise HTTPException(\n                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,\n                detail="Error exchanging authorization code"\n            )\n    \n    async def _get_user_info(self, access_token: str) -> Dict[str, Any]:\n        """\n        Obtener información del usuario desde Microsoft Graph.\n        \n        Args:\n            access_token: Token de acceso de Azure AD\n            \n        Returns:\n            Información del usuario\n        """\n        headers = {\n            "Authorization": f"Bearer {access_token}",\n            "Content-Type": "application/json"\n        }\n        \n        try:\n            async with httpx.AsyncClient() as client:\n                response = await client.get(\n                    "https://graph.microsoft.com/v1.0/me",\n                    headers=headers\n                )\n                \n                if response.status_code != 200:\n                    logger.error(f"Error obteniendo info de usuario: {response.status_code} - {response.text}")\n                    raise HTTPException(\n                        status_code=status.HTTP_400_BAD_REQUEST,\n                        detail="Error retrieving user information"\n                    )\n                \n                user_data = response.json()\n                \n                # Mapear datos de Azure AD a nuestro formato\n                return {\n                    "azure_object_id": user_data.get("id"),\n                    "email": user_data.get("mail") or user_data.get("userPrincipalName"),\n                    "username": user_data.get("userPrincipalName"),\n                    "full_name": user_data.get("displayName"),\n                    "given_name": user_data.get("givenName"),\n                    "surname": user_data.get("surname"),\n                    "job_title": user_data.get("jobTitle"),\n                    "office_location": user_data.get("officeLocation"),\n                    "department": user_data.get("department")\n                }\n                \n        except httpx.RequestError as e:\n            logger.error(f"Error de red obteniendo info de usuario: {e}")\n            raise HTTPException(\n                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,\n                detail="Network error retrieving user information"\n            )\n        except Exception as e:\n            logger.error(f"Error inesperado obteniendo info de usuario: {e}")\n            raise HTTPException(\n                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,\n                detail="Unexpected error retrieving user information"\n            )\n    \n    async def refresh_access_token(self, refresh_token: str) -> Dict[str, Any]:\n        """\n        Refrescar token de acceso usando refresh token.\n        \n        Args:\n            refresh_token: Token de refresco\n            \n        Returns:\n            Nuevos tokens\n        """\n        if not self.app:\n            raise HTTPException(\n                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,\n                detail="Azure OAuth not configured"\n            )\n        \n        try:\n            result = self.app.acquire_token_by_refresh_token(\n                refresh_token=refresh_token,\n                scopes=self.scopes\n            )\n            \n            if "access_token" not in result:\n                error_description = result.get("error_description", "Unknown error")\n                logger.error(f"Error refrescando token: {error_description}")\n                raise HTTPException(\n                    status_code=status.HTTP_401_UNAUTHORIZED,\n                    detail="Error refreshing token"\n                )\n            \n            return {\n                "access_token": result["access_token"],\n                "refresh_token": result.get("refresh_token", refresh_token),\n                "expires_in": result.get("expires_in")\n            }\n            \n        except HTTPException:\n            raise\n        except Exception as e:\n            logger.error(f"Error refrescando token: {e}")\n            raise HTTPException(\n                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,\n                detail="Error refreshing access token"\n            )\n    \n    def create_user_from_azure_info(self, user_info: Dict[str, Any]) -> UserCreate:\n        """\n        Crear objeto UserCreate desde información de Azure AD.\n        \n        Args:\n            user_info: Información del usuario de Azure AD\n            \n        Returns:\n            Objeto UserCreate\n        """\n        # Determinar rol basado en información de Azure (implementar lógica de negocio)\n        role = self._determine_user_role(user_info)\n        \n        return UserCreate(\n            email=user_info["email"],\n            username=user_info["username"],\n            full_name=user_info["full_name"],\n            role=role,\n            password=None  # No password for OAuth users\n        )\n    \n    def _determine_user_role(self, user_info: Dict[str, Any]) -> str:\n        """\n        Determinar rol del usuario basado en información de Azure AD.\n        \n        Args:\n            user_info: Información del usuario\n            \n        Returns:\n            Rol del usuario\n        """\n        # Implementar lógica de negocio para determinar roles\n        # Por ejemplo, basado en departamento, job title, o grupos de Azure AD\n        \n        job_title = user_info.get("job_title", "").lower()\n        department = user_info.get("department", "").lower()\n        \n        # Lógica de ejemplo\n        if any(keyword in job_title for keyword in ["admin", "manager", "director"]):\n            return "admin"\n        elif any(keyword in department for keyword in ["compliance", "legal", "risk"]):\n            return "analyst"\n        else:\n            return "reader"\n\nclass GoogleOAuthProvider:\n    """\n    Proveedor OAuth para Google (implementación básica).\n    Expandir según necesidades.\n    """\n    \n    def __init__(self):\n        # TODO: Implementar Google OAuth si se requiere\n        self.client_id = None\n        self.client_secret = None\n        logger.info("Google OAuth provider initialized (not implemented)")\n    \n    def get_authorization_url(self, redirect_uri: str, state: Optional[str] = None) -> str:\n        raise HTTPException(\n            status_code=status.HTTP_501_NOT_IMPLEMENTED,\n            detail="Google OAuth not implemented"\n        )\n\n# Instancias de proveedores\nazure_oauth = AzureOAuthProvider()\ngoogle_oauth = GoogleOAuthProvider()