# <Asset Management Tool (AMT) for managing Water Supply Asset by Community Level.>
#     Copyright (C) 2021 Smart Tech Solution Pvt. Ltd.

#     This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.
#     This is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License for more details.
#     You should have received a copy of the GNU Affero General Public License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.

from django.contrib import admin
from django.urls import path,include
from django.conf.urls.static import static
from django.conf import settings
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from . views import home_page, return_help_page

urlpatterns = [
    path('admin/', admin.site.urls),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('swagger/', SpectacularSwaggerView.as_view(url_name='schema'), name='schema-swagger-ui'),
    path('redoc/', SpectacularRedocView.as_view(url_name='schema'), name='schema-redoc'),
    path('api/v1/', include('users.api.urls', namespace='users'), name = 'users'),
    path('api/v1/', include('config_pannel.api.urls', namespace='config_pannel')),
    path('api/v1/', include('finance.api.urls', namespace='finance')),
    path('api/v1/', include('maintenance.api.urls', namespace='maintenance')),
    path('api/v1/', include('telemetry.api.urls', namespace='telemetry')),
   
   path('main-config/', include('config_pannel.urls', namespace='main-config')),
   path('', home_page, name="home"),
   path('help/',return_help_page, name="help-page")

]+static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
