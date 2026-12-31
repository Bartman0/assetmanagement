How to setup with Docker
1) Clone the project to local 
	git clone -b master https://github.com/smarttechsolution/assetmanagement.git

2) Docker should be installed
	https://docs.docker.com/engine/install/

3) Go to project root directory i.e asset-management

4) Run the command in terminal

	sudo sh run_ams.sh
  
  and wait until the the image is ready.

5) If you want to create superuser manually

	docker-compose exec web python manage.py createsuperuser

Congratulation!! its Done.

	Everything is served by nginx on ports 80 and 443, the only published ports:
	the web app on https://localhost/, the API on /api/v1/ and Django's pages on /main-config/ and /admin/.
	Without a certificate in ./nginx-certs (fullchain.pem and privkey.pem) nginx uses a
	self-signed one, so the browser warns once.

	Go to https://localhost/main-config/login to create new water system.

For development, add compose.dev.yml (source mounted, hot reload, ports on 127.0.0.1 only):

	docker compose -f docker-compose.yml -f compose.dev.yml up -d

	Web app (Vite, hot reload): http://localhost:5173
	Django directly:            http://localhost:8000
	Production image (nginx):   https://localhost:8443

To down the docker containers

	docker-compose  down --rmi all