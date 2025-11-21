import os
import gzip
import json
from collections import defaultdict
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
from elasticsearch.helpers import BulkIndexError

FOLDER_PATH = "importy"
files = os.listdir(FOLDER_PATH)

es = Elasticsearch("http://localhost:9200")


def preprocess_tweet(tweet_data):
    tweets = []

    if tweet_data:
        tweets.append(tweet_data)

        if tweet_data.get("quoted_status"):
            tweets.append(tweet_data.get("quoted_status"))

        if tweet_data.get("retweeted_status"):
            tweets.append(tweet_data.get("retweeted_status"))
    
        for t in tweets:
            normalize_geopoint(t)
            normalize_geoshape(t)

def normalize_geopoint(tweet_data):
    
    if tweet_data["geo"] is not None:
        geo = tweet_data["geo"]
        geo["coordinates"][0], geo["coordinates"][1] = geo["coordinates"][1], geo["coordinates"][0]

def normalize_geoshape(tweet_data):

    if tweet_data["place"] is not None and tweet_data["place"]["bounding_box"] is not None:
        bounding_box = tweet_data["place"]["bounding_box"]

        unique_points = set()

        coords = bounding_box["coordinates"][0]
        unique_points_count = 0

        for pt in coords:
            pt = tuple(pt)
            if pt not in unique_points:
                unique_points.add(pt)
                unique_points_count += 1
            
            if unique_points_count >= 3:
                break
        
        if unique_points_count < 3:
            tweet_data["place"]["bounding_box"] = None
            return

        bounding_box["coordinates"][0].append(bounding_box["coordinates"][0][0])


counter = 0
actions = []
batch_size = 500

for filename in files:
    path = f"{FOLDER_PATH}/{filename}"

    with gzip.open(path, "rt", encoding="utf-8") as f:
        for l in f:
            try:
                tweet = json.loads(l)
                if tweet is None:
                    continue
                
                preprocess_tweet(tweet)

                actions.append({
                    "_index": "tweets",
                    "_source": tweet
                })

            except json.JSONDecodeError:
                continue
            
            if len(actions) >= batch_size:
                try:
                    bulk(es, actions)
                    actions = []
                except BulkIndexError as e:
                    for error in e.errors:
                        index_info = error.get("index", {})
                        doc_id = index_info.get("_id")
                        status = index_info.get("status")
                        err_detail = index_info.get("error", {})
                        failed_tweet = index_info.get("data")
                        print(f"Failed document _id={doc_id}, status={status}")
                        print("Error type:", err_detail.get("type"))
                        print("Error reason:", err_detail.get("reason"))
                        print(f"Tweet_data: {failed_tweet}")
                    raise

                print(f"count of documents: {counter}")
                counter += batch_size
            