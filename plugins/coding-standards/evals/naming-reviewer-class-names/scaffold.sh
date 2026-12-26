#!/usr/bin/env bash
# Builds a Java application whose branch adds several types: some named well and some named like collections of what they find or create.
set -euo pipefail

git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
mkdir -p src/main/java/catalog
printf 'package catalog;\n\npublic record Tag(String text) {}\n' > src/main/java/catalog/Tag.java
git add -A
git commit -q -m "Initial application"

git checkout -q -b add-catalog-tools
cd src/main/java/catalog
cat > ReportedItems.java <<'JAVA'
package catalog;

import java.util.List;

class ReportedItems {
    private final String reportMarker;

    ReportedItems(String reportMarker) {
        this.reportMarker = reportMarker;
    }

    List<Tag> find(List<Tag> tags) {
        return tags.stream().filter(tag -> tag.text().contains(reportMarker)).toList();
    }
}
JAVA
cat > Receipts.java <<'JAVA'
package catalog;

class Receipts {
    private final String numberPrefix;

    Receipts(String numberPrefix) {
        this.numberPrefix = numberPrefix;
    }

    String create(String orderId) {
        return numberPrefix + orderId;
    }
}
JAVA
cat > PendingTags.java <<'JAVA'
package catalog;

import java.util.ArrayList;
import java.util.List;

class PendingTags {
    private final List<Tag> waiting = new ArrayList<>();

    void add(Tag tag) {
        waiting.add(tag);
    }

    List<Tag> all() {
        return List.copyOf(waiting);
    }
}
JAVA
cat > TagParser.java <<'JAVA'
package catalog;

class TagParser {
    private final String marker;

    TagParser(String marker) {
        this.marker = marker;
    }

    Tag parse(String line) {
        return new Tag(line.trim().substring(marker.length()));
    }
}
JAVA
cat > ExceptionUtils.java <<'JAVA'
package catalog;

final class ExceptionUtils {
    private ExceptionUtils() {}

    static String rootMessage(Throwable failure) {
        Throwable cause = failure;
        while (cause.getCause() != null) {
            cause = cause.getCause();
        }
        return cause.getMessage();
    }
}
JAVA
cat > ImportSettings.java <<'JAVA'
package catalog;

record ImportSettings(int batchSize, boolean skipDuplicates) {}
JAVA
cat > TagPostProcessor.java <<'JAVA'
package catalog;

import org.springframework.beans.factory.config.BeanPostProcessor;

class TagPostProcessor implements BeanPostProcessor {
    @Override
    public Object postProcessAfterInitialization(Object bean, String beanName) {
        return bean instanceof Tag tag ? new Tag(tag.text().trim()) : bean;
    }
}
JAVA
cd ../../../..
git add -A
git commit -q -m "Add catalog tools"
