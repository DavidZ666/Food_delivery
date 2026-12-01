FROM nginxinc/nginx-unprivileged:1.27-alpine

COPY docker/frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend /usr/share/nginx/html/app

EXPOSE 8080
