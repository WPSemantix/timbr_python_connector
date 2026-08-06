import pytimbr.timbr_connector as timbr

def exportOntology(cursor, path):
    cursor.execute('export ontology owl')
    # Fetch results
    rows = cursor.fetchall()
    # Save the results
    with open(path, "w") as outputFile:
        for row in rows:
            outputFile.write(row[0] + "\n")

def exportConcept(cursor, path, concept, limit="1000000"):
    query = f"export rdf concept {concept}"
    if limit is not None:
        query += f" LIMIT {limit}"

    cursor.execute(query)
    rows = cursor.fetchall()

    with open(path, "w") as outputFile:
        for row in rows:
            outputFile.write(row[0] + "\n")


def exportRelationship(cursor, path, relationship, limit="1000000"):
    query = f"export rdf relationship {relationship}"
    if limit is not None:
        query += f" LIMIT {limit}"
    cursor.execute(query)
    rows = cursor.fetchall()

    with open(path, "w") as outputFile:
        for row in rows:
            outputFile.write(row[0] + "\n")

if __name__ == '__main__':
    # username - Use 'token' as the username when connecting using a Timbr token, otherwise it's the user name.
    username = 'token'
    # userpass - Should be the token value if using a token as a username, otherwise its the user's password.
    userpass = '<TIMBR_TOKEN>'
    # hostname - The IP / Hostname of the Timbr platform.
    hostname = '<TIMBR_HOSTNAME>'
    # port - Timbr default port 443
    port = '443'
    # ontology - the ontology / knowledge graph to connect to.
    ontology = '<ONTOLOGY_NAME>'
    # enabled_ssl - Change to false if SSL is disabled.
    enabled_ssl = 'true'

    # Initiate a connection object
    conn = timbr.get_connection(
    hostname = hostname,
    port = port,
    ontology = ontology,
    username = username,
    password = userpass,
    enabled_ssl = enabled_ssl,
    http_path = '/timbr-server'
  )
    
    # Export ontology, concept and relationships
    path = "<OUTPUT_FOLDER>"
    concept = "<CONCEPT_NAME>"
    relationship = "<RELATIONSHIP_NAME>"
    limit = "10000"
    
    with conn.cursor() as cursor:
        exportOntology(cursor, path + "ontology_" + ontology + ".ttl")
        exportConcept(cursor, path + "concept_" + concept + ".ttl", concept, limit)
        exportRelationship(cursor, path + "relationship_" + relationship + ".ttl", relationship, limit)
