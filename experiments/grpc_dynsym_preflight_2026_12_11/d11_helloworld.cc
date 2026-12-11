#include <chrono>
#include <iostream>
#include <string>

#include <grpcpp/grpcpp.h>
#include "helloworld.grpc.pb.h"

class Greeter final : public helloworld::Greeter::Service {
    grpc::Status SayHello(grpc::ServerContext*, const helloworld::HelloRequest* request,
                          helloworld::HelloReply* reply) override {
        reply->set_message("Hello " + request->name());
        return grpc::Status::OK;
    }
};

int main() {
    Greeter service;
    int port = 0;
    grpc::ServerBuilder builder;
    builder.AddListeningPort("127.0.0.1:0", grpc::InsecureServerCredentials(), &port);
    builder.RegisterService(&service);
    auto server = builder.BuildAndStart();
    if (!server || port == 0) {
        return 1;
    }

    auto channel = grpc::CreateChannel("127.0.0.1:" + std::to_string(port),
                                       grpc::InsecureChannelCredentials());
    auto stub = helloworld::Greeter::NewStub(channel);
    grpc::ClientContext context;
    context.set_deadline(std::chrono::system_clock::now() + std::chrono::seconds(10));
    helloworld::HelloRequest request;
    helloworld::HelloReply reply;
    request.set_name("Tizen");
    auto status = stub->SayHello(&context, request, &reply);
    server->Shutdown();
    if (!status.ok() || reply.message() != "Hello Tizen") {
        std::cerr << status.error_message() << '\n';
        return 2;
    }
    std::cout << reply.message() << '\n';
}
