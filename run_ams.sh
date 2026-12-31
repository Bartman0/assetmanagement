# chmod +x entrypoint.sh
docker-compose  down --rmi all
docker-compose up -d --build db
echo "Waiting for DB to run....."
sleep 20
docker-compose up -d --build web

#for migration
#docker-compose exec web python manage.py flush --no-input
docker-compose exec web python manage.py migrate
echo -n "Do you want to create superuser (y/n)? "
read answer

if [ "$answer" != "${answer#[Yy]}" ] ;then # this grammar (the #[] operator) means that the variable $answer where any Y or y in 1st position will be dropped if they exist.
    docker-compose exec web python manage.py createsuperuser
else
    echo No
fi
docker-compose up -d --build nginx
sleep 3
docker-compose up -d --build redis
sleep 15
docker-compose up -d --build celery
sleep 20
# Beat is its own service now (docs/runbook-tokentap.md). Don't also start a worker with -B:
# two beats send every scheduled task, and so every reminder, twice.
docker-compose up -d --build celery-beat
echo "Congratulation!!!"
# nginx is the only way in (ports 80 and 443). Without a certificate in ./nginx-certs it uses a
# self-signed one, so the browser warns once.
echo "Go to browser and open https://localhost/main-config/login"
