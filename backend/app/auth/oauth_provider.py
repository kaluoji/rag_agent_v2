from typing import Optional, Dict, Any
import logging
import secrets
from urllib.parse import urlencode
import httpx
from msal import ConfidentialClientApplication
from fastapi import HTTPException, status

from app.core.config import settings
from app.auth.models import UserCreate

logger = logging.getLogger(__name__)


class AzureOAuthProvider:
    """
    Proveedor OAuth para Azure AD/Microsoft 365.
    Maneja autenticación y autorización con Azure AD.
    """

    def __init__(self):
        """Inicializar proveedor Azure OAuth."""
        self.client_id = settings.AZURE_CLIENT_ID
        self.client_secret = settings.AZURE_CLIENT_SECRET
        self.tenant_id = settings.AZURE_TENANT_ID
        self.authority = f"{settings.AZURE_AUTHORITY}/{self.tenant_id}"

        # Scopes requeridos para el acceso
        self.scopes = ["User.Read", "email", "profile", "openid"]

        # Crear aplicación MSAL si está configurada
        if all([self.client_id, self.client_secret, self.tenant_id]):
            self.app = ConfidentialClientApplication(
                client_id=self.client_id,
                client_credential=self.client_secret,
                authority=self.authority
            )
            logger.info("Azure OAuth provider initialized successfully")
        else:
            self.app = None
            logger.warning("Azure OAuth not configured - missing client credentials")

    def get_authorization_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        """
        Generar URL de autorización para Azure AD.

        Args:
            redirect_uri: URI de redirección después de la autorización
            state: Parámetro de estado para seguridad (opcional)

        Returns:
            URL de autorización de Azure AD
        """
        if not self.app:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Azure OAuth not configured"
            )

        # Generar estado aleatorio si no se proporciona
        if not state:
            state = secrets.token_urlsafe(32)

        try:
            # Generar URL de autorización usando MSAL
            auth_url = self.app.get_authorization_request_url(
                scopes=self.scopes,
                redirect_uri=redirect_uri,
                state=state
            )

            logger.info(f"Generated Azure authorization URL for redirect_uri: {redirect_uri}")
            return auth_url

        except Exception as e:
            logger.error(f"Error generando URL de autorización: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error generating authorization URL"
            )

    async def exchange_code_for_token(self, code: str, redirect_uri: str) -> Dict[str, Any]:
        """
        Intercambiar código de autorización por tokens de acceso.

        Args:
            code: Código de autorización de Azure AD
            redirect_uri: URI de redirección usada en la autorización

        Returns:
            Diccionario con tokens y información del usuario
        """
        if not self.app:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Azure OAuth not configured"
            )

        try:
            # Intercambiar código por token usando MSAL
            result = self.app.acquire_token_by_authorization_code(
                code=code,
                scopes=self.scopes,
                redirect_uri=redirect_uri
            )

            # Verificar si el intercambio fue exitoso
            if "access_token" not in result:
                error_description = result.get("error_description", "Unknown error")
                logger.error(f"Error obteniendo token: {error_description}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Error obtaining token: {error_description}"
                )

            # Obtener información del usuario
            user_info = await self._get_user_info(result["access_token"])

            return {
                "access_token": result["access_token"],
                "refresh_token": result.get("refresh_token"),
                "expires_in": result.get("expires_in"),
                "user_info": user_info
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error intercambiando código por token: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error exchanging authorization code"
            )

    async def _get_user_info(self, access_token: str) -> Dict[str, Any]:
        """
        Obtener información del usuario desde Microsoft Graph.

        Args:
            access_token: Token de acceso de Azure AD

        Returns:
            Información del usuario
        """
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    "https://graph.microsoft.com/v1.0/me",
                    headers=headers
                )

                if response.status_code != 200:
                    logger.error(f"Error obteniendo info de usuario: {response.status_code} - {response.text}")
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Error retrieving user information"
                    )

                user_data = response.json()

                # Mapear datos de Azure AD a nuestro formato
                return {
                    "azure_object_id": user_data.get("id"),
                    "email": user_data.get("mail") or user_data.get("userPrincipalName"),
                    "username": user_data.get("userPrincipalName"),
                    "full_name": user_data.get("displayName"),
                    "given_name": user_data.get("givenName"),
                    "surname": user_data.get("surname"),
                    "job_title": user_data.get("jobTitle"),
                    "office_location": user_data.get("officeLocation"),
                    "department": user_data.get("department")
                }

        except httpx.RequestError as e:
            logger.error(f"Error de red obteniendo info de usuario: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Network error retrieving user information"
            )
        except Exception as e:
            logger.error(f"Error inesperado obteniendo info de usuario: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unexpected error retrieving user information"
            )

    async def refresh_access_token(self, refresh_token: str) -> Dict[str, Any]:
        """
        Refrescar token de acceso usando refresh token.

        Args:
            refresh_token: Token de refresco

        Returns:
            Nuevos tokens
        """
        if not self.app:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Azure OAuth not configured"
            )

        try:
            result = self.app.acquire_token_by_refresh_token(
                refresh_token=refresh_token,
                scopes=self.scopes
            )

            if "access_token" not in result:
                error_description = result.get("error_description", "Unknown error")
                logger.error(f"Error refrescando token: {error_description}")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Error refreshing token"
                )

            return {
                "access_token": result["access_token"],
                "refresh_token": result.get("refresh_token", refresh_token),
                "expires_in": result.get("expires_in")
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error refrescando token: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error refreshing access token"
            )

    def create_user_from_azure_info(self, user_info: Dict[str, Any]) -> UserCreate:
        """
        Crear objeto UserCreate desde información de Azure AD.

        Args:
            user_info: Información del usuario de Azure AD

        Returns:
            Objeto UserCreate
        """
        # Determinar rol basado en información de Azure (implementar lógica de negocio)
        role = self._determine_user_role(user_info)

        return UserCreate(
            email=user_info["email"],
            username=user_info["username"],
            full_name=user_info["full_name"],
            role=role,
            password=None  # No password for OAuth users
        )

    def _determine_user_role(self, user_info: Dict[str, Any]) -> str:
        """
        Determinar rol del usuario basado en información de Azure AD.

        Args:
            user_info: Información del usuario

        Returns:
            Rol del usuario
        """
        # Implementar lógica de negocio para determinar roles
        # Por ejemplo, basado en departamento, job title, o grupos de Azure AD

        job_title = user_info.get("job_title", "").lower()
        department = user_info.get("department", "").lower()

        # Lógica de ejemplo
        if any(keyword in job_title for keyword in ["admin", "manager", "director"]):
            return "admin"
        elif any(keyword in department for keyword in ["compliance", "legal", "risk"]):
            return "analyst"
        else:
            return "reader"


class GoogleOAuthProvider:
    """
    Proveedor OAuth para Google (implementación básica).
    Expandir según necesidades.
    """

    def __init__(self):
        # TODO: Implementar Google OAuth si se requiere
        self.client_id = None
        self.client_secret = None
        logger.info("Google OAuth provider initialized (not implemented)")

    def get_authorization_url(self, redirect_uri: str, state: Optional[str] = None) -> str:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Google OAuth not implemented"
        )


# Lazy-loaded provider instances
_azure_oauth_instance = None
_google_oauth_instance = None


def get_azure_oauth() -> AzureOAuthProvider:
    """Get Azure OAuth provider instance (lazy-loaded)."""
    global _azure_oauth_instance
    if _azure_oauth_instance is None:
        _azure_oauth_instance = AzureOAuthProvider()
    return _azure_oauth_instance


def get_google_oauth() -> GoogleOAuthProvider:
    """Get Google OAuth provider instance (lazy-loaded)."""
    global _google_oauth_instance
    if _google_oauth_instance is None:
        _google_oauth_instance = GoogleOAuthProvider()
    return _google_oauth_instance


# For backward compatibility, provide the old interface
azure_oauth = get_azure_oauth
google_oauth = get_google_oauth